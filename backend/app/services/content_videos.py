"""Illustrative videos for challenges, classes (groups) and lessons.

Each content item owns at most one reel (``content_videos``). The reel core
generates it once, on the first request, and every later viewer reuses the
stored mp4. It is only generated again when the previous attempt failed, got
stuck, its file disappeared (ephemeral disk) or a teacher asks for it.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Challenge, ContentVideo, Grupo, Lesson, Reel, Rol, Usuario
from app.permissions import ensure_can_manage_group, ensure_can_view_group, forbidden, is_admin
from app.services.storage import get_storage_backend

CONTENT_TYPES = ("challenge", "group", "lesson")
STALE_AFTER = timedelta(minutes=20)  # a render that never finished (e.g. process restart)
TOPIC_MAX = 200  # same limit as ReelCreate.tema
STAFF = {Rol.ADMIN.value, Rol.DIRECTOR.value, Rol.DOCENTE.value}


@dataclass
class ContentRef:
    title: str
    topic: str
    level: str
    group: Grupo | None


def _not_found(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=detail)


def resolve_content(db: Session, current: Usuario, content_type: str, content_id: int) -> ContentRef:
    """Load the content item and check that ``current`` may see it."""
    if content_type == "challenge":
        challenge = db.get(Challenge, content_id)
        if not challenge or not challenge.active:
            raise _not_found("Reto no encontrado.")
        return ContentRef(challenge.title, f"{challenge.title}. {challenge.prompt}"[:TOPIC_MAX], "primaria", None)

    if content_type == "group":
        group = db.get(Grupo, content_id)
        if not group or not group.activo:
            raise _not_found("Grupo no encontrado.")
        ensure_can_view_group(db, current, group)
        subject = group.subject or "Repaso general"
        grade = f" para {group.grado} grado" if group.grado else ""
        return ContentRef(f"{subject} · {group.nombre}", f"{subject}{grade} de primaria"[:TOPIC_MAX], "primaria", group)

    if content_type == "lesson":
        lesson = db.get(Lesson, content_id)
        if not lesson or not lesson.active:
            raise _not_found("Lección no encontrada.")
        group = db.get(Grupo, lesson.group_id)
        ensure_can_view_group(db, current, group)
        return ContentRef(lesson.title, lesson.topic[:TOPIC_MAX], lesson.level, group)

    raise _not_found("Tipo de contenido no encontrado.")


def _aware(moment: datetime) -> datetime:
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def video_status(reel: Reel | None) -> str:
    """none | pending | processing | ready | error | stale | expired."""
    if reel is None:
        return "none"
    if reel.status in ("pending", "processing"):
        last_change = _aware(reel.updated_at or reel.created_at)
        return "stale" if datetime.now(timezone.utc) - last_change > STALE_AFTER else reel.status
    if reel.status == "ready":
        asset = reel.media_asset
        if asset is None or not get_storage_backend(asset.storage_provider).exists(asset.object_key):
            return "expired"
        return "ready"
    return "error"


REUSABLE = {"pending", "processing", "ready"}


def get_row(db: Session, content_type: str, content_id: int) -> ContentVideo | None:
    return db.scalar(
        select(ContentVideo).where(ContentVideo.content_type == content_type, ContentVideo.content_id == content_id)
    )


def ensure_can_regenerate(current: Usuario, ref: ContentRef) -> None:
    """Forcing a new video is for staff; on classes and lessons, only staff that manages the group."""
    if current.rol not in STAFF:
        raise forbidden("Solo el personal docente puede volver a generar un video.")
    if ref.group is not None:
        ensure_can_manage_group(current, ref.group)
    elif not is_admin(current) and current.plantel_id is None:
        raise forbidden()


def needs_generation(row: ContentVideo | None, regenerate: bool) -> bool:
    if row is None or row.reel is None:
        return True
    return regenerate or video_status(row.reel) not in REUSABLE
