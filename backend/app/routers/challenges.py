import re
import secrets
import unicodedata
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.catalog import SUBJECTS, catalog
from app.config import settings
from app.db import get_db
from app.deps import get_optional_user, require_roles
from app.models import Challenge, Rol, Usuario
from app.permissions import (
    ensure_can_manage_challenge,
    get_visible_challenge,
    is_admin,
    tenant_id,
    visible_challenges_filter,
)
from app.schemas import ChallengeCreate, ChallengeOut

router = APIRouter(tags=["challenges"])

DbSession = Annotated[Session, Depends(get_db)]
OptionalUser = Annotated[Usuario | None, Depends(get_optional_user)]
Author = Annotated[Usuario, Depends(require_roles(Rol.ADMIN, Rol.DIRECTOR, Rol.DOCENTE))]


def _slug(title: str) -> str:
    ascii_title = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode("ascii")
    base = re.sub(r"[^a-z0-9]+", "-", ascii_title.lower()).strip("-")[:40] or "reto"
    return f"{base}-{secrets.token_hex(3)}"


@router.get("/catalog")
def get_catalog() -> dict:
    """Rubric, subjects, levels and activity options. Public: no personal data."""
    return catalog(settings.current_period)


@router.get("/challenges", response_model=list[ChallengeOut])
def list_challenges(
    db: DbSession, current: OptionalUser, subject: str | None = None
) -> list[Challenge]:
    """Shared bank (public) plus, for school members, their school's own challenges."""
    stmt = select(Challenge).where(Challenge.active)
    clause = visible_challenges_filter(current)
    if clause is not None:
        stmt = stmt.where(clause)
    challenges = db.scalars(stmt.order_by(Challenge.id)).all()
    return [c for c in challenges if subject is None or subject in c.subjects]


@router.post("/challenges", response_model=ChallengeOut, status_code=status.HTTP_201_CREATED)
def create_challenge(payload: ChallengeCreate, db: DbSession, current: Author) -> Challenge:
    """Teacher/director adds a challenge to their school's bank (admin: shared bank)."""
    unknown = [s for s in payload.subjects if s not in SUBJECTS]
    if unknown:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Materia no válida: {', '.join(unknown)}.",
        )
    challenge = Challenge(
        slug=_slug(payload.title),
        title=payload.title.strip(),
        subjects=list(dict.fromkeys(payload.subjects)),
        prompt=payload.prompt.strip(),
        reading=(payload.reading or "").strip() or None,
        examples=[],
        plantel_id=None if is_admin(current) else tenant_id(current),
        created_by=current.id,
    )
    db.add(challenge)
    db.commit()
    db.refresh(challenge)
    return challenge


@router.delete("/challenges/{challenge_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_challenge(challenge_id: int, db: DbSession, current: Author) -> Response:
    """Soft delete: results and videos that point to it keep working."""
    challenge = get_visible_challenge(db, current, challenge_id)
    ensure_can_manage_challenge(current, challenge)
    challenge.active = False
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/challenges/{slug}", response_model=ChallengeOut)
def get_challenge(slug: str, db: DbSession, current: OptionalUser) -> Challenge:
    stmt = select(Challenge).where(Challenge.slug == slug, Challenge.active)
    clause = visible_challenges_filter(current)
    if clause is not None:
        stmt = stmt.where(clause)
    challenge = db.scalar(stmt)
    if not challenge:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reto no encontrado.")
    return challenge
