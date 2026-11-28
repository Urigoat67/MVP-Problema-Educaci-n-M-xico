from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.acceso import obtener_alumno_visible, obtener_grupo_visible, puede_ver_grupo
from app.db import get_db
from app.deps import require_roles
from app.models import Grupo, Plantel, Resultado, Reto, Rol, Usuario
from app.schemas import FilaClasificacion, PerfilAlumno, TableroEscuela, TableroGrupo
from app.services import analitica

router = APIRouter(prefix="/analitica", tags=["analítica"])


def _perfil(db: Session, current: Usuario, alumno: Usuario) -> dict:
    grupos = [g for g in alumno.grupos_alumno if g.activo]
    if current.rol != Rol.ALUMNO.value:
        grupos = [g for g in grupos if puede_ver_grupo(current, g)] or grupos
    df = analitica.cargar(db, alumno_ids=[alumno.id])
    perfil = analitica.perfil_alumno(
        df,
        alumno,
        grupos[0].nombre if grupos else None,
        para_alumno=current.id == alumno.id,
    )
    hechos = set(db.scalars(
        select(Resultado.reto_id).where(
            Resultado.alumno_id == alumno.id, Resultado.entregado, Resultado.reto_id.is_not(None)
        )
    ).all())
    perfil["retos_completados"] = sorted(hechos)
    perfil["reto_sugerido"] = _reto_sugerido(db, perfil["materia_a_reforzar"], hechos)
    return perfil


def _reto_sugerido(db: Session, materia: str | None, hechos: set[int]) -> Reto | None:
    """Primer reto pendiente de la materia más débil (o cualquiera pendiente)."""
    pendientes = [r for r in db.scalars(select(Reto).where(Reto.activo).order_by(Reto.id)).all()
                  if r.id not in hechos]
    return next((r for r in pendientes if materia in r.materias), pendientes[0] if pendientes else None)


@router.get("/alumnos/me", response_model=PerfilAlumno)
def mi_perfil(
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[Usuario, Depends(require_roles(Rol.ALUMNO))],
) -> dict:
    """Tablero del propio alumno: nivel, avance, fortalezas, metas y consejos."""
    return _perfil(db, current, current)


@router.get("/alumnos/me/clasificacion", response_model=list[FilaClasificacion])
def mi_clasificacion(
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[Usuario, Depends(require_roles(Rol.ALUMNO))],
    materia: str | None = None,
) -> list[dict]:
    """Posición del alumno en su grupo. Los compañeros aparecen solo con iniciales."""
    grupo = next((g for g in current.grupos_alumno if g.activo), None)
    if not grupo:
        return []
    alumnos = [a for a in grupo.alumnos if a.activo]
    df = analitica.cargar(db, grupo_ids=[grupo.id])
    return analitica.clasificacion(df, alumnos, current.id, materia)


@router.get("/alumnos/{alumno_id}", response_model=PerfilAlumno)
def perfil_alumno(
    alumno_id: int,
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[
        Usuario, Depends(require_roles(Rol.ADMIN, Rol.DIRECTOR, Rol.DOCENTE, Rol.ALUMNO))
    ],
) -> dict:
    alumno = obtener_alumno_visible(db, current, alumno_id)
    return _perfil(db, current, alumno)


@router.get("/grupos/{grupo_id}", response_model=TableroGrupo)
def tablero_grupo(
    grupo_id: int,
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[Usuario, Depends(require_roles(Rol.ADMIN, Rol.DIRECTOR, Rol.DOCENTE))],
) -> dict:
    return analitica.tablero_grupo(db, obtener_grupo_visible(db, current, grupo_id))


@router.get("/docente", response_model=TableroEscuela)
def tablero_docente(
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[Usuario, Depends(require_roles(Rol.DOCENTE))],
) -> dict:
    grupos = list(
        db.scalars(select(Grupo).where(Grupo.docente_id == current.id, Grupo.activo)).all()
    )
    return analitica.tablero_escuela(db, grupos, "Mis grupos")


@router.get("/plantel", response_model=TableroEscuela)
def tablero_plantel(
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[Usuario, Depends(require_roles(Rol.ADMIN, Rol.DIRECTOR))],
    plantel_id: int | None = None,
) -> dict:
    if current.rol != Rol.ADMIN.value:
        plantel_id = current.plantel_id
    plantel = db.get(Plantel, plantel_id) if plantel_id is not None else None
    if not plantel:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Plantel no encontrado.")
    grupos = list(
        db.scalars(select(Grupo).where(Grupo.plantel_id == plantel.id, Grupo.activo)).all()
    )
    return analitica.tablero_escuela(db, grupos, plantel.nombre)
