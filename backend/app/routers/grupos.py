from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_current_user, require_roles
from app.models import AlumnoGrupo, Grupo, Plantel, Rol, Usuario
from app.permissions import (
    ensure_can_manage_group,
    ensure_can_view_group,
    forbidden,
    get_plantel_member,
    scope_plantel_id,
    visible_groups_filter,
)
from app.schemas import GrupoCreate, GrupoOut, GrupoUpdate, StudentOut

router = APIRouter(prefix="/grupos", tags=["grupos"])

DbSession = Annotated[Session, Depends(get_db)]
Staff = Annotated[Usuario, Depends(require_roles(Rol.ADMIN, Rol.DIRECTOR, Rol.DOCENTE))]

BAD_TEACHER = "El docente_id debe corresponder a un docente activo de este plantel."
BAD_STUDENT = "El alumno_id debe corresponder a un alumno activo de este plantel."


def _get_grupo(db: Session, grupo_id: int) -> Grupo:
    grupo = db.get(Grupo, grupo_id)
    if not grupo:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Grupo no encontrado.")
    return grupo


@router.get("", response_model=list[GrupoOut])
def listar_grupos(
    db: DbSession,
    current: Annotated[Usuario, Depends(get_current_user)],
    plantel_id: int | None = None,
) -> list[Grupo]:
    """Admin/director: plantel groups. Docente: groups he teaches. Alumno: his groups."""
    stmt = select(Grupo)
    clause = visible_groups_filter(current)
    if clause is not None:
        stmt = stmt.where(clause)
    elif plantel_id is not None:
        stmt = stmt.where(Grupo.plantel_id == plantel_id)
    return list(db.scalars(stmt.order_by(Grupo.id)).all())


@router.post("", response_model=GrupoOut, status_code=status.HTTP_201_CREATED)
def crear_grupo(payload: GrupoCreate, db: DbSession, current: Staff) -> Grupo:
    plantel_id = scope_plantel_id(current, payload.plantel_id)
    if not db.get(Plantel, plantel_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Plantel no encontrado.")

    docente_id = payload.docente_id
    if current.rol == Rol.DOCENTE.value:
        if docente_id not in (None, current.id):
            raise forbidden("Un docente solo puede crear grupos propios.")
        docente_id = current.id
    elif docente_id is not None:
        get_plantel_member(db, docente_id, plantel_id, Rol.DOCENTE, BAD_TEACHER)

    grupo = Grupo(
        plantel_id=plantel_id,
        docente_id=docente_id,
        nombre=payload.nombre,
        grado=payload.grado,
        subject=payload.subject,
        schedule=payload.schedule,
    )
    db.add(grupo)
    db.commit()
    db.refresh(grupo)
    return grupo


@router.get("/{grupo_id}", response_model=GrupoOut)
def obtener_grupo(
    grupo_id: int, db: DbSession, current: Annotated[Usuario, Depends(get_current_user)]
) -> Grupo:
    grupo = _get_grupo(db, grupo_id)
    ensure_can_view_group(db, current, grupo)
    return grupo


@router.get("/{grupo_id}/alumnos", response_model=list[StudentOut])
def list_group_students(grupo_id: int, db: DbSession, current: Staff) -> list[Usuario]:
    """Roster of a group: its teacher, the plantel director or admin."""
    grupo = _get_grupo(db, grupo_id)
    ensure_can_view_group(db, current, grupo)
    return sorted((a for a in grupo.alumnos if a.activo), key=lambda a: a.nombre_completo)


@router.patch("/{grupo_id}", response_model=GrupoOut)
def actualizar_grupo(grupo_id: int, payload: GrupoUpdate, db: DbSession, current: Staff) -> Grupo:
    grupo = _get_grupo(db, grupo_id)
    ensure_can_manage_group(current, grupo)

    data = payload.model_dump(exclude_unset=True)
    if current.rol == Rol.DOCENTE.value and ({"docente_id", "activo"} & data.keys()):
        raise forbidden("Un docente no puede reasignar ni desactivar grupos.")
    if data.get("docente_id") is not None:
        get_plantel_member(db, data["docente_id"], grupo.plantel_id, Rol.DOCENTE, BAD_TEACHER)
    for key in ("nombre", "activo"):
        if key in data and data[key] is None:
            data.pop(key)

    for key, value in data.items():
        setattr(grupo, key, value)
    db.commit()
    db.refresh(grupo)
    return grupo


@router.post("/{grupo_id}/alumnos/{alumno_id}", status_code=status.HTTP_201_CREATED)
def agregar_alumno(grupo_id: int, alumno_id: int, db: DbSession, current: Staff) -> dict:
    grupo = _get_grupo(db, grupo_id)
    ensure_can_manage_group(current, grupo)
    get_plantel_member(db, alumno_id, grupo.plantel_id, Rol.ALUMNO, BAD_STUDENT)

    vinculado = db.scalar(
        select(AlumnoGrupo).where(
            AlumnoGrupo.alumno_id == alumno_id,
            AlumnoGrupo.grupo_id == grupo_id,
        )
    )
    if vinculado:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="El alumno ya está en el grupo.",
        )

    db.add(AlumnoGrupo(alumno_id=alumno_id, grupo_id=grupo_id))
    db.commit()
    return {"detail": "Alumno agregado al grupo."}


@router.delete("/{grupo_id}/alumnos/{alumno_id}", status_code=status.HTTP_204_NO_CONTENT)
def quitar_alumno(grupo_id: int, alumno_id: int, db: DbSession, current: Staff) -> None:
    grupo = _get_grupo(db, grupo_id)
    ensure_can_manage_group(current, grupo)

    vinculado = db.scalar(
        select(AlumnoGrupo).where(
            AlumnoGrupo.alumno_id == alumno_id,
            AlumnoGrupo.grupo_id == grupo_id,
        )
    )
    if vinculado:
        db.delete(vinculado)
        db.commit()
