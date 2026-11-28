from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.catalog import catalog
from app.config import settings
from app.db import get_db
from app.models import Challenge
from app.schemas import ChallengeOut

router = APIRouter(tags=["challenges"])

DbSession = Annotated[Session, Depends(get_db)]


@router.get("/catalog")
def get_catalog() -> dict:
    """Rubric, subjects, levels and activity options. Public: no personal data."""
    return catalog(settings.current_period)


@router.get("/challenges", response_model=list[ChallengeOut])
def list_challenges(db: DbSession, subject: str | None = None) -> list[Challenge]:
    """Challenge bank (shared by every plantel). Public: it only holds teaching material."""
    challenges = db.scalars(select(Challenge).where(Challenge.active).order_by(Challenge.id)).all()
    return [c for c in challenges if subject is None or subject in c.subjects]


@router.get("/challenges/{slug}", response_model=ChallengeOut)
def get_challenge(slug: str, db: DbSession) -> Challenge:
    challenge = db.scalar(select(Challenge).where(Challenge.slug == slug, Challenge.active))
    if not challenge:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reto no encontrado.")
    return challenge
