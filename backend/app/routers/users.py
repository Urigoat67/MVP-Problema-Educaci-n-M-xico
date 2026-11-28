import re
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Response, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.db import get_db
from app.deps import require_roles
from app.models import Grupo, Plantel, Rol, Usuario
from app.permissions import (
    ensure_can_assign_role,
    ensure_can_manage_group,
    ensure_can_manage_user,
    ensure_can_view_user,
    forbidden,
    scope_plantel_id,
    visible_users_filter,
)
from app.schemas import PasswordReset, UserCreate, UserOut, UserUpdate
from app.security import hash_password
from app.services import excel_users
from app.services.credentials import email_taken, username_taken

router = APIRouter(prefix="/users", tags=["users"])

DbSession = Annotated[Session, Depends(get_db)]
AdminOrDirector = Annotated[Usuario, Depends(require_roles(Rol.ADMIN, Rol.DIRECTOR))]
Staff = Annotated[Usuario, Depends(require_roles(Rol.ADMIN, Rol.DIRECTOR, Rol.DOCENTE))]
ImportRole = Literal["alumno", "docente"]


def _get_user(db: Session, user_id: int) -> Usuario:
    user = db.get(Usuario, user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Usuario no encontrado.")
    return user


def _get_plantel(db: Session, plantel_id: int) -> Plantel:
    plantel = db.get(Plantel, plantel_id)
    if not plantel:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Plantel no encontrado.")
    return plantel


def _conflict(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=detail)


def _commit_or_conflict(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise _conflict("Conflicto con datos existentes (usuario o correo duplicado).")


def _xlsx_response(
    content: bytes, filename: str, headers: dict[str, str] | None = None
) -> Response:
    return Response(
        content=content,
        media_type=excel_users.XLSX_MEDIA_TYPE,
        headers={"Content-Disposition": f'attachment; filename="{filename}"', **(headers or {})},
    )


def _file_label(plantel: Plantel | None) -> str:
    return re.sub(r"[^A-Za-z0-9_-]", "_", plantel.clave) if plantel else "global"


# Listing / CRUD ------------------------------------------------------------
@router.get("", response_model=list[UserOut])
def listar_usuarios(
    db: DbSession,
    current: Staff,
    rol: Rol | None = None,
    plantel_id: int | None = None,
) -> list[Usuario]:
    """Admin: all. Director: own plantel. Docente: himself + alumnos of his groups."""
    stmt = select(Usuario)
    clause = visible_users_filter(current)
    if clause is not None:
        stmt = stmt.where(clause)
    elif plantel_id is not None:
        stmt = stmt.where(Usuario.plantel_id == plantel_id)
    if rol is not None:
        stmt = stmt.where(Usuario.rol == rol.value)
    return list(db.scalars(stmt.order_by(Usuario.id)).all())


@router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def crear_usuario(payload: UserCreate, db: DbSession, current: AdminOrDirector) -> Usuario:
    plantel_id = scope_plantel_id(current, payload.plantel_id)
    ensure_can_assign_role(current, payload.rol)
    if username_taken(db, payload.username):
        raise _conflict("El nombre de usuario ya existe.")
    email = payload.email.lower() if payload.email else None
    if email and email_taken(db, email):
        raise _conflict("El correo ya está registrado.")
    if payload.rol == Rol.ADMIN:
        plantel_id = None
    elif plantel_id is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="plantel_id es obligatorio para usuarios que no son admin.",
        )
    else:
        _get_plantel(db, plantel_id)

    user = Usuario(
        nombre_completo=payload.nombre_completo,
        username=payload.username,
        email=email,
        password_hash=hash_password(payload.password),
        rol=payload.rol.value,
        plantel_id=plantel_id,
    )
    db.add(user)
    _commit_or_conflict(db)
    db.refresh(user)
    return user


# Excel (declared before /{user_id} so the static paths win) -----------------
@router.get("/excel-template")
def descargar_plantilla(current: AdminOrDirector, rol: ImportRole | None = None) -> Response:
    """``?rol=alumno|docente``: template for that role only (no ``rol`` column)."""
    name = {"alumno": "plantilla_alumnos.xlsx", "docente": "plantilla_profesores.xlsx"}.get(
        rol or "", "plantilla_usuarios_aula.xlsx"
    )
    return _xlsx_response(excel_users.build_template(rol), name)


@router.post("/import-excel")
def importar_excel(
    file: UploadFile,
    db: DbSession,
    current: AdminOrDirector,
    plantel_id: int | None = None,
    rol: ImportRole | None = None,
) -> Response:
    """Bulk create docentes/alumnos; returns the credentials workbook.

    ``?rol=alumno|docente`` forces that role on every row (single-role templates).
    """
    target_id = scope_plantel_id(current, plantel_id)
    if target_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Indica el plantel_id destino de la importación.",
        )
    plantel = _get_plantel(db, target_id)
    if not (file.filename or "").lower().endswith(".xlsx"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El archivo debe tener extensión .xlsx.",
        )
    content = file.file.read(excel_users.MAX_UPLOAD_BYTES + 1)
    if len(content) > excel_users.MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="El archivo supera el máximo de 5 MB.",
        )
    try:
        rows = excel_users.read_import_rows(content, default_role=rol)
    except excel_users.ExcelImportError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    results = excel_users.import_users(db, plantel, rows)
    workbook = excel_users.build_credentials_workbook(results, plantel)
    _commit_or_conflict(db)
    errors = sum(r.estado == excel_users.STATUS_ERROR for r in results)
    return _xlsx_response(
        workbook,
        f"credenciales_generadas_{_file_label(plantel)}.xlsx",
        {"X-Import-Created": str(len(results) - errors), "X-Import-Errors": str(errors)},
    )


@router.get("/export-excel")
def exportar_excel(
    db: DbSession, current: AdminOrDirector, plantel_id: int | None = None
) -> Response:
    """Roster of the plantel (admin without plantel_id: everyone). Never passwords."""
    target_id = scope_plantel_id(current, plantel_id)
    plantel = _get_plantel(db, target_id) if target_id is not None else None
    stmt = select(Usuario).options(
        selectinload(Usuario.grupos_alumno), selectinload(Usuario.grupos_docente)
    )
    if target_id is not None:
        stmt = stmt.where(Usuario.plantel_id == target_id)
    users = db.scalars(stmt.order_by(Usuario.rol, Usuario.nombre_completo)).all()
    return _xlsx_response(
        excel_users.build_roster(users), f"padron_usuarios_{_file_label(plantel)}.xlsx"
    )


@router.post("/reset-passwords-excel")
def restablecer_passwords_excel(
    payload: PasswordReset, db: DbSession, current: AdminOrDirector
) -> Response:
    """New temporary passwords for ``user_ids`` and/or the alumnos of ``grupo_id``."""
    if not payload.user_ids and payload.grupo_id is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Indica user_ids o grupo_id.",
        )
    targets: dict[int, Usuario] = {}
    if payload.user_ids:
        ids = set(payload.user_ids)
        found = db.scalars(select(Usuario).where(Usuario.id.in_(ids))).all()
        missing = ids - {u.id for u in found}
        if missing:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Usuarios no encontrados: {sorted(missing)}.",
            )
        targets.update({u.id: u for u in found})
    plantel: Plantel | None = None
    if payload.grupo_id is not None:
        grupo = db.get(Grupo, payload.grupo_id)
        if not grupo:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Grupo no encontrado."
            )
        ensure_can_manage_group(current, grupo)
        targets.update({u.id: u for u in grupo.alumnos})
    if not targets:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No hay usuarios para restablecer.",
        )
    # All-or-nothing: a single foreign or privileged target rejects the request.
    for user in targets.values():
        ensure_can_manage_user(current, user)

    users = sorted(targets.values(), key=lambda u: u.id)
    plantel_ids = {u.plantel_id for u in users}
    if len(plantel_ids) == 1 and None not in plantel_ids:
        plantel = db.get(Plantel, plantel_ids.pop())
    rows = excel_users.reset_passwords(users)
    workbook = excel_users.build_credentials_workbook(rows, plantel)
    db.commit()
    return _xlsx_response(workbook, f"credenciales_restablecidas_{_file_label(plantel)}.xlsx")


# Single user ---------------------------------------------------------------
@router.get("/{user_id}", response_model=UserOut)
def obtener_usuario(user_id: int, db: DbSession, current: Staff) -> Usuario:
    user = _get_user(db, user_id)
    ensure_can_view_user(db, current, user)
    return user


@router.patch("/{user_id}", response_model=UserOut)
def actualizar_usuario(
    user_id: int, payload: UserUpdate, db: DbSession, current: AdminOrDirector
) -> Usuario:
    user = _get_user(db, user_id)
    ensure_can_manage_user(current, user)
    data = payload.model_dump(exclude_unset=True)

    new_role = data.pop("rol", None)
    if new_role is not None and new_role.value != user.rol:
        if user.id == current.id:
            raise forbidden("No puedes cambiar tu propio rol.")
        ensure_can_assign_role(current, new_role)
        if new_role != Rol.ADMIN and user.plantel_id is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="El usuario necesita plantel para ese rol.",
            )
        user.rol = new_role.value

    if data.get("activo") is False and user.id == current.id:
        raise forbidden("No puedes desactivar tu propia cuenta.")

    password = data.pop("password", None)
    if password:
        user.password_hash = hash_password(password)
        # Set by someone else = temporary password.
        user.must_change_password = user.id != current.id

    if data.get("email"):
        data["email"] = data["email"].lower()
        stmt = select(Usuario.id).where(
            func.lower(Usuario.email) == data["email"], Usuario.id != user.id
        )
        if db.scalar(stmt.limit(1)) is not None:
            raise _conflict("El correo ya está registrado.")

    for key, value in data.items():
        if value is None and key in ("nombre_completo", "activo"):
            continue
        setattr(user, key, value)

    _commit_or_conflict(db)
    db.refresh(user)
    return user


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def desactivar_usuario(user_id: int, db: DbSession, current: AdminOrDirector) -> None:
    user = _get_user(db, user_id)
    ensure_can_manage_user(current, user)
    if user.id == current.id:
        raise forbidden("No puedes desactivar tu propia cuenta.")
    user.activo = False
    db.commit()
