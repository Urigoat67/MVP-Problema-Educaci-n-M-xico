from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Response, status
from fastapi.responses import FileResponse, RedirectResponse
from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_reels_user
from app.models import Reel, Usuario
from app.permissions import is_admin, is_independent, tenant_id
from app.schemas import ReelCreate, ReelOut
from app.services.reels import generar_reel
from app.services.storage import get_storage_backend

router = APIRouter(prefix="/reels", tags=["reels"])

DbSession = Annotated[Session, Depends(get_db)]
# None only when settings.reels_require_auth is False (anonymous demo mode).
ReelsUser = Annotated[Usuario | None, Depends(get_reels_user)]


def _visible_reels(current: Usuario | None) -> Select:
    """Admin: all. School users: reels of their plantel. Independent: own reels.

    Anonymous (demo mode): anonymous reels.
    """
    stmt = select(Reel)
    if current is None:
        return stmt.where(Reel.user_id.is_(None))
    if is_admin(current):
        return stmt
    if is_independent(current):
        return stmt.where(Reel.user_id == current.id)
    authors = select(Usuario.id).where(Usuario.plantel_id == tenant_id(current))
    return stmt.where(Reel.user_id.in_(authors))


def _get_visible_reel(db: Session, current: Usuario | None, reel_id: int) -> Reel:
    reel = db.scalar(_visible_reels(current).where(Reel.id == reel_id))
    if not reel:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reel no encontrado.")
    return reel


@router.post("", response_model=ReelOut, status_code=status.HTTP_201_CREATED)
def crear_reel(
    payload: ReelCreate,
    background: BackgroundTasks,
    db: DbSession,
    current: ReelsUser,
) -> Reel:
    if current is not None and not is_admin(current) and not is_independent(current):
        tenant_id(current)
    reel = Reel(
        tema=payload.tema,
        nivel=payload.nivel,
        status="pending",
        user_id=current.id if current else None,
    )
    db.add(reel)
    db.commit()
    db.refresh(reel)
    background.add_task(generar_reel, reel.id)
    return reel


@router.get("", response_model=list[ReelOut])
def listar_reels(db: DbSession, current: ReelsUser) -> list[Reel]:
    return list(db.scalars(_visible_reels(current).order_by(Reel.id.desc())).all())


@router.get("/{reel_id}/video", response_model=None)
def ver_video(reel_id: int, db: DbSession, current: ReelsUser) -> Response:
    reel = _get_visible_reel(db, current, reel_id)
    if reel.status != "ready" or not reel.file_path:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="El video aún no está listo.",
        )
    asset = reel.media_asset
    if asset is not None and asset.storage_provider != "local":
        url = get_storage_backend(asset.storage_provider).get_download_url(
            asset.object_key, filename=asset.original_filename, content_type="video/mp4"
        )
        return RedirectResponse(url, status_code=status.HTTP_307_TEMPORARY_REDIRECT)
    if asset is not None:
        path = get_storage_backend("local").resolve_local_path(asset.object_key)
    else:  # legacy reel: file_path is a plain filesystem path
        path = Path(reel.file_path)
    if path is None or not path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="El video ya no está disponible; vuelve a generarlo.",
        )
    return FileResponse(path, media_type="video/mp4", filename=f"reel-{reel.id}.mp4")


@router.get("/{reel_id}", response_model=ReelOut)
def obtener_reel(reel_id: int, db: DbSession, current: ReelsUser) -> Reel:
    return _get_visible_reel(db, current, reel_id)
