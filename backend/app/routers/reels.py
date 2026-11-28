from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Response, status
from fastapi.responses import FileResponse, RedirectResponse
from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_reels_user, require_roles
from app.models import AlumnoGrupo, ContentVideo, Grupo, Lesson, Reel, Rol, Usuario
from app.permissions import ensure_can_view_group, is_admin, is_independent, tenant_id
from app.routers.media import _sign_file_url as sign_file_url
from app.schemas import ClassReelOut, ReelCreate, ReelOut
from app.services.content_videos import video_status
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


Staff = Annotated[Usuario, Depends(require_roles(Rol.ADMIN, Rol.DIRECTOR, Rol.DOCENTE))]


@router.get("/class/{group_id}", response_model=list[ClassReelOut])
def class_reels(group_id: int, db: DbSession, current: Staff) -> list[dict]:
    """Every reel already generated inside a class, newest first.

    The class video, its lessons' videos and the reels its students created.
    Docente: only classes he teaches; director: his plantel; admin: any.
    """
    group = db.get(Grupo, group_id)
    if group is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Grupo no encontrado.")
    ensure_can_view_group(db, current, group)

    lessons = {l.id: l.title for l in db.scalars(select(Lesson).where(Lesson.group_id == group.id))}
    content_rows = db.execute(
        select(ContentVideo.content_type, ContentVideo.content_id, Reel)
        .join(Reel, Reel.id == ContentVideo.reel_id)
        .where(
            ((ContentVideo.content_type == "group") & (ContentVideo.content_id == group.id))
            | ((ContentVideo.content_type == "lesson") & ContentVideo.content_id.in_(list(lessons) or [-1]))
        )
    ).all()
    content_reel_ids = select(ContentVideo.reel_id).where(ContentVideo.reel_id.is_not(None))
    students = select(AlumnoGrupo.alumno_id).where(AlumnoGrupo.grupo_id == group.id)
    student_rows = db.execute(
        select(Reel, Usuario.nombre_completo)
        .join(Usuario, Usuario.id == Reel.user_id)
        .where(Reel.user_id.in_(students), Reel.id.not_in(content_reel_ids))
    ).all()

    def item(reel: Reel, source: str, label: str, author: str | None) -> dict:
        state = video_status(reel)
        return {
            "reel_id": reel.id,
            "title": reel.titulo or reel.tema,
            "topic": reel.tema,
            "status": state,
            "duration": reel.duracion,
            "source": source,
            "source_label": label,
            "author_name": author,
            "created_at": reel.created_at,
            "video_url": sign_file_url(reel.media_asset_id) if state == "ready" else None,
        }

    items = [
        item(reel, "class", "Video de la clase", None)
        if kind == "group"
        else item(reel, "lesson", f"Lección: {lessons.get(content_id, '')}", None)
        for kind, content_id, reel in content_rows
    ]
    items += [item(reel, "student", "Creado por un alumno", name) for reel, name in student_rows]
    return sorted(items, key=lambda entry: entry["created_at"], reverse=True)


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
