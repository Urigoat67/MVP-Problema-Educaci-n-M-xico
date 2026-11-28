from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.catalogo import catalogo
from app.config import settings
from app.db import get_db
from app.models import Reto
from app.schemas import RetoOut

router = APIRouter(tags=["retos"])


@router.get("/catalogo")
def obtener_catalogo() -> dict:
    """Rúbrica, materias, niveles y opciones de actividad. Público: no contiene datos personales."""
    return catalogo(settings.periodo_actual)


@router.get("/retos", response_model=list[RetoOut])
def listar_retos(db: Annotated[Session, Depends(get_db)], materia: str | None = None) -> list[Reto]:
    retos = db.scalars(select(Reto).where(Reto.activo).order_by(Reto.id)).all()
    return [r for r in retos if materia is None or materia in r.materias]


@router.get("/retos/{slug}", response_model=RetoOut)
def obtener_reto(slug: str, db: Annotated[Session, Depends(get_db)]) -> Reto:
    reto = db.scalar(select(Reto).where(Reto.slug == slug, Reto.activo))
    if not reto:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Reto no encontrado.")
    return reto
