from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import require_roles
from app.models import Plantel, Rol, Usuario
from app.permissions import ensure_same_plantel, forbidden, is_admin, tenant_id
from app.schemas import PlantelCreate, PlantelOut, PlantelUpdate
from app.services.credentials import school_code_taken, unique_join_code

router = APIRouter(prefix="/planteles", tags=["planteles"])

AdminOrDirector = Annotated[Usuario, Depends(require_roles(Rol.ADMIN, Rol.DIRECTOR))]


def _get_plantel(db: Session, plantel_id: int) -> Plantel:
    plantel = db.get(Plantel, plantel_id)
    if not plantel:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Plantel no encontrado.")
    return plantel


def _ensure_code_free(db: Session, code: str, detail: str) -> None:
    if school_code_taken(db, code):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=detail)


@router.get("", response_model=list[PlantelOut])
def listar_planteles(
    db: Annotated[Session, Depends(get_db)], current: AdminOrDirector
) -> list[Plantel]:
    if is_admin(current):
        return list(db.scalars(select(Plantel)).all())
    return [_get_plantel(db, tenant_id(current))]


@router.post("", response_model=PlantelOut, status_code=status.HTTP_201_CREATED)
def crear_plantel(
    payload: PlantelCreate,
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[Usuario, Depends(require_roles(Rol.ADMIN))],
) -> Plantel:
    _ensure_code_free(db, payload.clave, "Ya existe un plantel con esa clave.")
    if payload.join_code:
        join_code = payload.join_code.upper()
        _ensure_code_free(db, join_code, "Ese código de inscripción ya está en uso.")
    else:
        join_code = unique_join_code(db)
    plantel = Plantel(
        nombre=payload.nombre,
        clave=payload.clave,
        join_code=join_code,
        allow_self_registration=payload.allow_self_registration,
    )
    db.add(plantel)
    db.commit()
    db.refresh(plantel)
    return plantel


@router.get("/{plantel_id}", response_model=PlantelOut)
def obtener_plantel(
    plantel_id: int, db: Annotated[Session, Depends(get_db)], current: AdminOrDirector
) -> Plantel:
    plantel = _get_plantel(db, plantel_id)
    ensure_same_plantel(current, plantel.id)
    return plantel


@router.patch("/{plantel_id}", response_model=PlantelOut)
def actualizar_plantel(
    plantel_id: int,
    payload: PlantelUpdate,
    db: Annotated[Session, Depends(get_db)],
    current: AdminOrDirector,
) -> Plantel:
    plantel = _get_plantel(db, plantel_id)
    ensure_same_plantel(current, plantel.id)
    # Every PlantelUpdate column is NOT NULL: an explicit null means "no change".
    data = {k: v for k, v in payload.model_dump(exclude_unset=True).items() if v is not None}
    if "activo" in data and not is_admin(current):
        raise forbidden("Solo un administrador puede activar o desactivar planteles.")
    if data.get("clave") and data["clave"].upper() != plantel.clave.upper():
        _ensure_code_free(db, data["clave"], "Ya existe un plantel con esa clave.")
    for key, value in data.items():
        setattr(plantel, key, value)
    db.commit()
    db.refresh(plantel)
    return plantel
