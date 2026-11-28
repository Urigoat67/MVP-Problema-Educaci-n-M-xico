from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_current_user
from app.models import ContentVideo, Reel, Usuario
from app.routers.media import _sign_file_url as sign_file_url  # same signed-URL scheme as /media
from app.schemas import ContentVideoOut
from app.services import content_videos as videos
from app.services import reels as reel_service

router = APIRouter(prefix="/videos", tags=["videos"])

DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[Usuario, Depends(get_current_user)]


def _out(content_type: str, content_id: int, ref: videos.ContentRef, row: ContentVideo | None,
         current: Usuario) -> dict:
    reel = row.reel if row else None
    state = videos.video_status(reel)
    try:
        videos.ensure_can_regenerate(current, ref)
        can_regenerate = True
    except HTTPException:  # only a flag for the UI
        can_regenerate = False
    return {
        "content_type": content_type,
        "content_id": content_id,
        "title": ref.title,
        "status": state,
        "can_regenerate": can_regenerate,
        "video_title": reel.titulo if reel else None,
        "duration": reel.duracion if reel else None,
        "error": reel.error if reel and state == "error" else None,
        "video_url": sign_file_url(reel.media_asset_id) if state == "ready" else None,
    }


@router.get("/{content_type}/{content_id}", response_model=ContentVideoOut)
def get_video(content_type: str, content_id: int, db: DbSession, current: CurrentUser) -> dict:
    """State of the illustrative video. Never generates anything."""
    ref = videos.resolve_content(db, current, content_type, content_id)
    return _out(content_type, content_id, ref, videos.get_row(db, content_type, content_id), current)


@router.post("/{content_type}/{content_id}", response_model=ContentVideoOut)
def request_video(
    content_type: str,
    content_id: int,
    background: BackgroundTasks,
    db: DbSession,
    current: CurrentUser,
    regenerate: bool = False,
) -> dict:
    """Generate the video once. If it already exists (or is rendering) it is reused as is.

    Anyone who can see the content may trigger the first generation; forcing a
    new version (``regenerate=true``) is for staff that manages the content.
    """
    ref = videos.resolve_content(db, current, content_type, content_id)
    if regenerate:
        videos.ensure_can_regenerate(current, ref)
    row = videos.get_row(db, content_type, content_id)
    if not videos.needs_generation(row, regenerate):
        return _out(content_type, content_id, ref, row, current)

    reel = Reel(tema=ref.topic, nivel=ref.level, status="pending", user_id=current.id)
    db.add(reel)
    db.flush()
    if row is None:
        row = ContentVideo(content_type=content_type, content_id=content_id)
        db.add(row)
    row.reel_id = reel.id
    row.requested_by = current.id
    try:
        db.commit()
    except IntegrityError:  # another viewer created it at the same moment: reuse theirs
        db.rollback()
        return _out(content_type, content_id, ref, videos.get_row(db, content_type, content_id), current)
    db.refresh(row)
    background.add_task(reel_service.generar_reel, reel.id)
    return _out(content_type, content_id, ref, row, current)
