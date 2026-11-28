"""Unified media API: uploads, external links, listing and permission-checked delivery.

Postgres stores only pointers (``media_assets``); bytes go to the configured
``StorageBackend`` (local disk today, S3-compatible tomorrow).
"""

import io
import logging
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Annotated, BinaryIO

import jwt
from fastapi import APIRouter, Depends, Form, HTTPException, Query, Response, UploadFile, status
from fastapi.responses import FileResponse, RedirectResponse
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.deps import get_current_user, get_optional_user
from app.models import MediaAsset, MediaCategory, Plantel, Reel, StorageProvider, Usuario
from app.permissions import (
    OUT_OF_TENANT,
    can_access_media,
    ensure_can_delete_media,
    ensure_can_upload_media,
    forbidden,
    is_admin,
    is_independent,
    tenant_id,
    visible_media_filter,
)
from app.schemas import (
    ExternalLinkCreate,
    MediaAssetOut,
    MediaMetadata,
    MediaUrlOut,
    MediaVisibility,
    PresignUploadOut,
    PresignUploadRequest,
)
from app.services.storage import (
    StorageBackend,
    build_object_key,
    get_storage_backend,
    optimize_image,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/media", tags=["media"])

DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[Usuario, Depends(get_current_user)]

# mime -> (kind, extension). Images are always re-encoded to WebP.
ALLOWED_MIME: dict[str, tuple[str, str]] = {
    "image/jpeg": ("image", "webp"),
    "image/png": ("image", "webp"),
    "image/webp": ("image", "webp"),
    "video/mp4": ("video", "mp4"),
    "video/webm": ("video", "webm"),
    "application/pdf": ("doc", "pdf"),
}
# Cheap magic-byte check so a renamed .exe/.html can't pass as video/pdf.
_SIGNATURES = {
    "video/mp4": lambda head: head[4:8] == b"ftyp",
    "video/webm": lambda head: head.startswith(b"\x1a\x45\xdf\xa3"),
    "application/pdf": lambda head: head.startswith(b"%PDF-"),
}
_CHUNK = 1024 * 1024
_SIGNATURE_CLAIM = "media"

NOT_FOUND = "Archivo no encontrado."
UNSUPPORTED = "Tipo de archivo no permitido. Usa JPG, PNG, WebP, MP4, WebM o PDF."


def _max_bytes(kind: str) -> int:
    megabytes = {
        "image": settings.media_max_image_mb,
        "video": settings.media_max_video_mb,
        "doc": settings.media_max_doc_mb,
    }[kind]
    return megabytes * 1024 * 1024


def _copy_limited(upload: UploadFile, limit: int, dest: BinaryIO) -> int:
    size = 0
    while chunk := upload.file.read(_CHUNK):
        size += len(chunk)
        if size > limit:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"El archivo supera el límite de {limit // (1024 * 1024)} MB.",
            )
        dest.write(chunk)
    if size == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="El archivo está vacío."
        )
    return size


def _clean_filename(filename: str | None, extension: str) -> str:
    name = Path(filename or "archivo").name.strip()[:200] or "archivo"
    return f"{Path(name).stem or 'archivo'}.{extension}"


def _resolve_plantel(db: Session, current: Usuario, requested: int | None) -> int | None:
    if is_independent(current):
        return None
    if not is_admin(current):
        return tenant_id(current)
    if requested is not None and db.get(Plantel, requested) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Plantel no encontrado.")
    return requested


def _new_asset(
    plantel_id: int | None, current: Usuario, meta: MediaMetadata, **fields: object
) -> MediaAsset:
    return MediaAsset(
        plantel_id=plantel_id,
        owner_id=current.id,
        category=meta.category.value,
        # No school to share with: personal accounts only keep private files.
        visibility="private" if is_independent(current) else meta.visibility,
        entity_type=meta.entity_type,
        entity_id=meta.entity_id,
        title=meta.title,
        notes_text=meta.notes_text,
        **fields,
    )


def _commit_or_cleanup(db: Session, asset: MediaAsset, storage: StorageBackend) -> None:
    """Persist the pointer; if the DB fails, don't leave orphan bytes behind."""
    try:
        db.add(asset)
        db.commit()
    except Exception:
        db.rollback()
        storage.delete(asset.object_key)
        raise
    db.refresh(asset)


def _get_accessible_asset(db: Session, current: Usuario, asset_id: str) -> MediaAsset:
    asset = db.get(MediaAsset, asset_id)
    if asset is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=NOT_FOUND)
    if not can_access_media(current, asset, db):
        if not is_admin(current) and asset.plantel_id != current.plantel_id:
            raise forbidden(OUT_OF_TENANT)
        raise forbidden()
    return asset


def _sign_file_url(asset_id: str) -> str:
    """Short-lived URL usable from <img>/<video> (no Authorization header)."""
    exp = datetime.now(timezone.utc) + timedelta(seconds=settings.media_url_expire_seconds)
    token = jwt.encode(
        {_SIGNATURE_CLAIM: asset_id, "exp": exp},
        settings.secret_key,
        algorithm=settings.jwt_algorithm,
    )
    return f"{settings.api_v1_prefix}/media/{asset_id}/file?signature={token}"


def _valid_signature(signature: str, asset_id: str) -> bool:
    try:
        claims = jwt.decode(signature, settings.secret_key, algorithms=[settings.jwt_algorithm])
    except jwt.PyJWTError:
        return False
    return claims.get(_SIGNATURE_CLAIM) == asset_id


def _remote_url(asset: MediaAsset) -> str:
    if asset.storage_provider == StorageProvider.EXTERNAL_URL.value:
        return asset.object_key
    url = get_storage_backend(asset.storage_provider).get_download_url(
        asset.object_key,
        filename=asset.original_filename,
        content_type=asset.mime_type,
        public=asset.visibility == "public",
    )
    if url is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=NOT_FOUND)
    return url


def _local_path(asset: MediaAsset) -> Path:
    path = get_storage_backend(asset.storage_provider).resolve_local_path(asset.object_key)
    if path is None or not path.is_file():
        # e.g. ephemeral container disk wiped on restart
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=NOT_FOUND)
    return path


@router.post("/upload", response_model=MediaAssetOut, status_code=status.HTTP_201_CREATED)
def upload_media(
    file: UploadFile,
    category: Annotated[MediaCategory, Form()],
    db: DbSession,
    current: CurrentUser,
    visibility: Annotated[MediaVisibility, Form()] = "plantel",
    entity_type: Annotated[str | None, Form(max_length=40)] = None,
    entity_id: Annotated[str | None, Form(max_length=64)] = None,
    title: Annotated[str | None, Form(max_length=200)] = None,
    notes_text: Annotated[str | None, Form(max_length=1000)] = None,
    plantel_id: Annotated[int | None, Form()] = None,
) -> MediaAsset:
    meta = MediaMetadata(
        category=category,
        visibility=visibility,
        entity_type=entity_type,
        entity_id=entity_id,
        title=title,
        notes_text=notes_text,
        plantel_id=plantel_id,
    )
    ensure_can_upload_media(current, meta.category.value, meta.visibility)
    mime = (file.content_type or "").split(";")[0].strip().lower()
    if mime not in ALLOWED_MIME:
        raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail=UNSUPPORTED)
    kind, extension = ALLOWED_MIME[mime]
    limit = _max_bytes(kind)
    plantel_id = _resolve_plantel(db, current, meta.plantel_id)
    object_key = build_object_key(plantel_id, meta.category.value, extension)
    storage = get_storage_backend()

    if kind == "image":
        buffer = io.BytesIO()
        _copy_limited(file, limit, buffer)
        try:
            data, mime, extension = optimize_image(buffer.getvalue())
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        storage.save_bytes(object_key, data, mime)
        size = len(data)
    else:
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir) / f"upload.{extension}"
            with tmp_path.open("wb") as tmp:
                size = _copy_limited(file, limit, tmp)
            with tmp_path.open("rb") as tmp:
                if not _SIGNATURES[mime](tmp.read(16)):
                    raise HTTPException(
                        status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                        detail="El contenido del archivo no coincide con su tipo.",
                    )
            storage.save_file(object_key, tmp_path, mime)

    asset = _new_asset(
        plantel_id,
        current,
        meta,
        storage_provider=storage.provider_name,
        bucket=storage.bucket_name,
        object_key=object_key,
        original_filename=_clean_filename(file.filename, extension),
        mime_type=mime,
        size_bytes=size,
    )
    _commit_or_cleanup(db, asset, storage)
    return asset


@router.post("/external-link", response_model=MediaAssetOut, status_code=status.HTTP_201_CREATED)
def register_external_link(
    payload: ExternalLinkCreate, db: DbSession, current: CurrentUser
) -> MediaAsset:
    """Pointer to an external resource (YouTube, Drive...): 0 bytes on our disk."""
    ensure_can_upload_media(current, payload.category.value, payload.visibility)
    url = str(payload.url)
    asset = _new_asset(
        _resolve_plantel(db, current, payload.plantel_id),
        current,
        payload,
        storage_provider=StorageProvider.EXTERNAL_URL.value,
        object_key=url,
        original_filename=(payload.title or url)[:255],
        mime_type=payload.mime_type,
        size_bytes=0,
    )
    db.add(asset)
    db.commit()
    db.refresh(asset)
    return asset


@router.post(
    "/presign-upload", response_model=PresignUploadOut, status_code=status.HTTP_201_CREATED
)
def presign_upload(payload: PresignUploadRequest, db: DbSession, current: CurrentUser) -> dict:
    """Direct browser -> bucket upload. Only available with STORAGE_BACKEND=s3.

    Note: files uploaded this way skip the server-side WebP optimization.
    """
    if settings.storage_backend != StorageProvider.S3.value:
        raise HTTPException(
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
            detail=(
                "Este entorno usa almacenamiento local; sube el archivo con "
                "POST /api/v1/media/upload."
            ),
        )
    ensure_can_upload_media(current, payload.category.value, payload.visibility)
    mime = payload.content_type.split(";")[0].strip().lower()
    if mime not in ALLOWED_MIME:
        raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail=UNSUPPORTED)
    kind, _ = ALLOWED_MIME[mime]
    if payload.size_bytes > _max_bytes(kind):
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="El archivo supera el límite permitido.",
        )
    extension = Path(payload.filename).suffix.lstrip(".").lower()[:10] or "bin"
    storage = get_storage_backend()
    plantel_id = _resolve_plantel(db, current, payload.plantel_id)
    object_key = build_object_key(plantel_id, payload.category.value, extension)
    expires_in = settings.s3_presigned_expire_seconds
    upload_url = storage.get_upload_url(object_key, mime, expires_in)
    asset = _new_asset(
        plantel_id,
        current,
        payload,
        storage_provider=storage.provider_name,
        bucket=storage.bucket_name,
        object_key=object_key,
        original_filename=_clean_filename(payload.filename, extension),
        mime_type=mime,
        size_bytes=payload.size_bytes,
    )
    db.add(asset)
    db.commit()
    db.refresh(asset)
    return {
        "asset": asset,
        "upload_url": upload_url,
        "headers": {"Content-Type": mime},
        "expires_in": expires_in,
    }


@router.get("", response_model=list[MediaAssetOut])
def list_media(
    db: DbSession,
    current: CurrentUser,
    category: MediaCategory | None = None,
    entity_type: str | None = None,
    entity_id: str | None = None,
    owner_id: int | None = None,
    plantel_id: int | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[MediaAsset]:
    stmt = select(MediaAsset)
    clause = visible_media_filter(current)
    if clause is not None:
        stmt = stmt.where(clause)
    if is_admin(current) and plantel_id is not None:
        stmt = stmt.where(MediaAsset.plantel_id == plantel_id)
    filters = {
        MediaAsset.category: category.value if category else None,
        MediaAsset.entity_type: entity_type,
        MediaAsset.entity_id: entity_id,
        MediaAsset.owner_id: owner_id,
    }
    for column, value in filters.items():
        if value is not None:
            stmt = stmt.where(column == value)
    stmt = stmt.order_by(MediaAsset.created_at.desc(), MediaAsset.id).limit(limit).offset(offset)
    return list(db.scalars(stmt).all())


@router.get("/{asset_id}/url", response_model=MediaUrlOut)
def get_media_url(asset_id: str, db: DbSession, current: CurrentUser) -> dict:
    asset = _get_accessible_asset(db, current, asset_id)
    if asset.storage_provider == StorageProvider.LOCAL.value:
        _local_path(asset)
        url, expires_in = _sign_file_url(asset.id), settings.media_url_expire_seconds
    elif asset.storage_provider == StorageProvider.EXTERNAL_URL.value:
        url, expires_in = asset.object_key, None
    else:
        url, expires_in = _remote_url(asset), settings.s3_presigned_expire_seconds
    return {
        "asset_id": asset.id,
        "provider": asset.storage_provider,
        "url": url,
        "mime_type": asset.mime_type,
        "expires_in": expires_in,
    }


@router.get("/{asset_id}/file", response_model=None)
def get_media_file(
    asset_id: str,
    db: DbSession,
    current: Annotated[Usuario | None, Depends(get_optional_user)],
    signature: str | None = None,
) -> Response:
    """Bearer token, or ``?signature=`` from ``GET /media/{id}/url``."""
    if signature is not None and _valid_signature(signature, asset_id):
        asset = db.get(MediaAsset, asset_id)
        if asset is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=NOT_FOUND)
    elif current is not None:
        asset = _get_accessible_asset(db, current, asset_id)
    else:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="No se pudo validar la credencial.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if asset.storage_provider != StorageProvider.LOCAL.value:
        return RedirectResponse(_remote_url(asset), status_code=status.HTTP_307_TEMPORARY_REDIRECT)
    return FileResponse(
        _local_path(asset),
        media_type=asset.mime_type,
        filename=asset.original_filename,
        content_disposition_type="inline",
        headers={"Cache-Control": "private, max-age=3600", "X-Content-Type-Options": "nosniff"},
    )


@router.delete("/{asset_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_media(asset_id: str, db: DbSession, current: CurrentUser) -> Response:
    asset = _get_accessible_asset(db, current, asset_id)
    ensure_can_delete_media(current, asset)
    if asset.storage_provider != StorageProvider.EXTERNAL_URL.value:
        try:
            get_storage_backend(asset.storage_provider).delete(asset.object_key)
        except Exception:  # noqa: BLE001 - never keep a pointer because of storage hiccups
            logger.warning("Could not delete object %s", asset.object_key, exc_info=True)
    db.execute(update(Reel).where(Reel.media_asset_id == asset.id).values(media_asset_id=None))
    db.delete(asset)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
