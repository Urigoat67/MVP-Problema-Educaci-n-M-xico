from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_current_user
from app.models import AlumnoGrupo, Grupo, Plantel, Rol, Usuario
from app.permissions import MANAGED_ROLES, forbidden
from app.schemas import (
    AuthResponse,
    IndependentRegistration,
    MeOut,
    PasswordChange,
    SchoolRegistration,
    SchoolRegistrationOut,
    Token,
    UserOut,
    UserRegistration,
)
from app.security import create_access_token, hash_password, verify_password
from app.services.credentials import (
    email_taken,
    find_plantel_by_code,
    school_code_taken,
    unique_join_code,
    unique_username,
    username_taken,
)

router = APIRouter(prefix="/auth", tags=["auth"])

DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[Usuario, Depends(get_current_user)]


def _conflict(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=detail)


def issue_token(user: Usuario) -> str:
    return create_access_token(user.id, extra={"rol": user.rol, "plantel_id": user.plantel_id})


def _ensure_identity_available(db: Session, username: str, email: str | None) -> None:
    if username_taken(db, username):
        raise _conflict("El nombre de usuario ya existe.")
    if email and email_taken(db, email):
        raise _conflict("El correo ya está registrado.")


def _commit_or_conflict(db: Session) -> None:
    """Commit atomically; a race on a unique column becomes a clean 409."""
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise _conflict("Los datos ya están registrados (usuario, correo o clave).")


@router.post("/login", response_model=Token)
def login(
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    db: DbSession,
) -> Token:
    identifier = form.username.strip().lower()
    column = Usuario.email if "@" in identifier else Usuario.username
    user = db.scalars(select(Usuario).where(func.lower(column) == identifier)).first()
    if not user or not verify_password(form.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Usuario o contraseña incorrectos.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.activo:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Usuario desactivado.",
        )
    return Token(access_token=issue_token(user))


@router.get("/me", response_model=MeOut)
def me(current: CurrentUser) -> MeOut:
    school = current.plantel.nombre if current.plantel else None
    return MeOut.model_validate(current).model_copy(update={"school_name": school})


@router.post(
    "/register-school",
    response_model=SchoolRegistrationOut,
    status_code=status.HTTP_201_CREATED,
)
def register_school(payload: SchoolRegistration, db: DbSession) -> SchoolRegistrationOut:
    """Public: create a plantel and its director in one transaction."""
    school_code = payload.school_code.strip().upper()
    username = payload.username.strip().lower()
    email = payload.email.lower()

    if school_code_taken(db, school_code):
        raise _conflict("Ya existe un plantel con esa clave.")
    _ensure_identity_available(db, username, email)

    plantel = Plantel(
        nombre=payload.school_name.strip(),
        clave=school_code,
        join_code=unique_join_code(db),
    )
    db.add(plantel)
    db.flush()
    director = Usuario(
        plantel_id=plantel.id,
        nombre_completo=payload.full_name.strip(),
        username=username,
        email=email,
        password_hash=hash_password(payload.password),
        rol=Rol.DIRECTOR.value,
    )
    db.add(director)
    _commit_or_conflict(db)
    db.refresh(plantel)
    db.refresh(director)
    return SchoolRegistrationOut(
        access_token=issue_token(director),
        user=UserOut.model_validate(director),
        plantel=plantel,
    )


def _find_group(db: Session, plantel_id: int, payload: UserRegistration) -> Grupo:
    stmt = select(Grupo).where(Grupo.plantel_id == plantel_id, Grupo.activo.is_(True))
    if payload.group_id is not None:
        stmt = stmt.where(Grupo.id == payload.group_id)
    else:
        stmt = stmt.where(func.lower(Grupo.nombre) == payload.group_name.strip().lower())
    grupo = db.scalars(stmt).first()
    if grupo is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Grupo no encontrado en el plantel.",
        )
    return grupo


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register(payload: UserRegistration, db: DbSession) -> AuthResponse:
    """Public: self-registration of docente/alumno into a plantel via its code."""
    if payload.role.value not in MANAGED_ROLES:
        raise forbidden("Solo puedes registrarte como docente o alumno.")
    if payload.role == Rol.DOCENTE and payload.email is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="El correo es obligatorio para docentes.",
        )
    wants_group = payload.group_id is not None or payload.group_name is not None
    if payload.role == Rol.DOCENTE and wants_group:
        raise forbidden(
            "Los docentes no pueden ligarse a un grupo al registrarse; pídelo a tu director."
        )

    plantel = find_plantel_by_code(db, payload.school_code)
    if plantel is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Código de escuela no válido.",
        )
    if not plantel.activo or not plantel.allow_self_registration:
        raise forbidden("Este plantel no permite el registro abierto.")

    username = payload.username.strip().lower()
    email = payload.email.lower() if payload.email else None
    _ensure_identity_available(db, username, email)
    grupo = _find_group(db, plantel.id, payload) if wants_group else None

    user = Usuario(
        plantel_id=plantel.id,
        nombre_completo=payload.full_name.strip(),
        username=username,
        email=email,
        password_hash=hash_password(payload.password),
        rol=payload.role.value,
    )
    db.add(user)
    db.flush()
    if grupo is not None:
        db.add(AlumnoGrupo(alumno_id=user.id, grupo_id=grupo.id))
    _commit_or_conflict(db)
    db.refresh(user)
    return AuthResponse(access_token=issue_token(user), user=UserOut.model_validate(user))


@router.post(
    "/register-independent",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
)
def register_independent(payload: IndependentRegistration, db: DbSession) -> AuthResponse:
    """Public: docente/alumno account with no school (personal resources only)."""
    email = payload.email.lower()
    if email_taken(db, email):
        raise _conflict("El correo ya está registrado.")
    local_part = email.split("@", 1)[0]
    user = Usuario(
        plantel_id=None,
        nombre_completo=(payload.full_name or local_part).strip(),
        username=unique_username(db, local_part, set()),
        email=email,
        password_hash=hash_password(payload.password),
        rol=payload.role,
    )
    db.add(user)
    _commit_or_conflict(db)
    db.refresh(user)
    return AuthResponse(access_token=issue_token(user), user=UserOut.model_validate(user))


@router.post("/change-password")
def change_password(payload: PasswordChange, current: CurrentUser, db: DbSession) -> dict:
    if not verify_password(payload.current_password, current.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La contraseña actual es incorrecta.",
        )
    if payload.new_password == payload.current_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La nueva contraseña debe ser distinta a la actual.",
        )
    current.password_hash = hash_password(payload.new_password)
    current.must_change_password = False
    db.commit()
    return {"detail": "Contraseña actualizada."}
