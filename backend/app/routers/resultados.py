from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.acceso import obtener_alumno_visible, obtener_grupo_visible
from app.config import settings
from app.db import get_db
from app.deps import get_current_user, require_roles
from app.models import AlumnoGrupo, Resultado, Rol, Usuario
from app.schemas import ResultadoCreate, ResultadoOut

router = APIRouter(prefix="/resultados", tags=["resultados"])


def _inscrito(db: Session, alumno_id: int, grupo_id: int) -> bool:
    return db.scalar(
        select(AlumnoGrupo.id).where(
            AlumnoGrupo.alumno_id == alumno_id, AlumnoGrupo.grupo_id == grupo_id
        )
    ) is not None


@router.post("", response_model=ResultadoOut, status_code=status.HTTP_201_CREATED)
def registrar_resultado(
    payload: ResultadoCreate,
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[Usuario, Depends(require_roles(Rol.ADMIN, Rol.DIRECTOR, Rol.DOCENTE))],
) -> Resultado:
    """El docente o la dirección registran la evaluación por rúbrica de un reto.

    Los alumnos no capturan puntajes: sus resultados los guarda
    `POST /evaluaciones` al evaluar su propuesta.
    """
    if payload.alumno_id is None or payload.grupo_id is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Indica alumno_id y grupo_id.")
    obtener_grupo_visible(db, current, payload.grupo_id)
    alumno = obtener_alumno_visible(db, current, payload.alumno_id)

    if not _inscrito(db, alumno.id, payload.grupo_id):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "El alumno no pertenece a ese grupo.")

    resultado = Resultado(
        alumno_id=alumno.id,
        grupo_id=payload.grupo_id,
        reto=payload.reto,
        materia=payload.materia.value,
        periodo=payload.periodo or settings.periodo_actual,
        entregado=payload.entregado,
        comprension=payload.comprension,
        datos=payload.datos,
        operaciones=payload.operaciones,
        conclusion=payload.conclusion,
        fuente="docente",
        registrado_por=current.id,
    )
    db.add(resultado)
    db.commit()
    db.refresh(resultado)
    return resultado


@router.get("", response_model=list[ResultadoOut])
def listar_resultados(
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[Usuario, Depends(get_current_user)],
    alumno_id: int | None = None,
    grupo_id: int | None = None,
) -> list[Resultado]:
    if current.rol == Rol.ALUMNO.value:
        alumno_id = current.id
    elif alumno_id is None and grupo_id is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Filtra por alumno_id o grupo_id.")

    stmt = select(Resultado).order_by(Resultado.fecha.desc())
    if alumno_id is not None:
        obtener_alumno_visible(db, current, alumno_id)
        stmt = stmt.where(Resultado.alumno_id == alumno_id)
    if grupo_id is not None:
        obtener_grupo_visible(db, current, grupo_id)
        stmt = stmt.where(Resultado.grupo_id == grupo_id)
    return list(db.scalars(stmt).all())
