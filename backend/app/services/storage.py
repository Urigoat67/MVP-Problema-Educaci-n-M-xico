"""File storage adapter: the DB keeps pointers, a ``StorageBackend`` keeps bytes.

``STORAGE_BACKEND=local`` (default, $0) writes under ``MEDIA_DIR``;
``STORAGE_BACKEND=s3`` targets any S3-compatible service (AWS S3, Cloudflare R2,
MinIO, Backblaze B2, Supabase Storage) with no code changes.
"""

from __future__ import annotations

import io
import shutil
import uuid
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any
from urllib.parse import quote

from PIL import Image, ImageOps

from app.config import settings

IMAGE_FORMATS = ("JPEG", "PNG", "WEBP")


class StorageBackend(ABC):
    provider_name: str
    bucket_name: str | None = None

    @abstractmethod
    def save_bytes(self, object_key: str, data: bytes, content_type: str) -> None: ...

    @abstractmethod
    def save_file(self, object_key: str, source_path: Path, content_type: str) -> None: ...

    @abstractmethod
    def exists(self, object_key: str) -> bool: ...

    @abstractmethod
    def delete(self, object_key: str) -> None:
        """Remove the object; must not fail if it is already gone."""

    @abstractmethod
    def get_download_url(
        self,
        object_key: str,
        filename: str | None = None,
        content_type: str | None = None,
        public: bool = False,
    ) -> str | None:
        """Direct URL to the object, or ``None`` when the API must stream it."""

    @abstractmethod
    def get_upload_url(
        self, object_key: str, content_type: str, expires_in: int = 600
    ) -> str | None:
        """Presigned direct-upload URL, or ``None`` if unsupported."""

    def resolve_local_path(self, object_key: str) -> Path | None:
        return None


class LocalFileStore(StorageBackend):
    provider_name = "local"

    def __init__(self, base_dir: str | Path | None = None) -> None:
        self.base_dir = Path(base_dir or settings.media_dir).resolve()

    def _path(self, object_key: str) -> Path:
        path = (self.base_dir / object_key).resolve()
        if path == self.base_dir or not path.is_relative_to(self.base_dir):
            raise ValueError("Ruta de archivo inválida.")
        return path

    def save_bytes(self, object_key: str, data: bytes, content_type: str) -> None:
        path = self._path(object_key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def save_file(self, object_key: str, source_path: Path, content_type: str) -> None:
        path = self._path(object_key)
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source_path, path)

    def exists(self, object_key: str) -> bool:
        return self._path(object_key).is_file()

    def delete(self, object_key: str) -> None:
        self._path(object_key).unlink(missing_ok=True)

    def get_download_url(self, object_key, filename=None, content_type=None, public=False):
        return None

    def get_upload_url(self, object_key, content_type, expires_in=600):
        return None

    def resolve_local_path(self, object_key: str) -> Path | None:
        return self._path(object_key)


@lru_cache(maxsize=4)
def create_s3_client(
    endpoint_url: str | None,
    region: str,
    access_key_id: str | None,
    secret_access_key: str | None,
) -> Any:
    try:
        import boto3  # lazy: local mode never pays the import cost
    except ImportError as exc:
        raise RuntimeError("STORAGE_BACKEND=s3 requiere el paquete boto3.") from exc
    return boto3.client(
        "s3",
        endpoint_url=endpoint_url,
        region_name=region,
        aws_access_key_id=access_key_id,
        aws_secret_access_key=secret_access_key,
    )


class S3FileStore(StorageBackend):
    provider_name = "s3"

    def __init__(self, client: Any | None = None) -> None:
        if not settings.s3_bucket:
            raise RuntimeError("STORAGE_BACKEND=s3 requiere S3_BUCKET.")
        if bool(settings.s3_access_key_id) != bool(settings.s3_secret_access_key):
            raise RuntimeError("Define S3_ACCESS_KEY_ID y S3_SECRET_ACCESS_KEY juntas (o ninguna).")
        self.bucket_name = settings.s3_bucket
        # `or None`: compose passes unset vars as "" and boto3 treats "" as a value.
        self.client = client or create_s3_client(
            settings.s3_endpoint_url or None,
            settings.s3_region,
            settings.s3_access_key_id or None,
            settings.s3_secret_access_key or None,
        )

    def save_bytes(self, object_key: str, data: bytes, content_type: str) -> None:
        self.client.put_object(
            Bucket=self.bucket_name, Key=object_key, Body=data, ContentType=content_type
        )

    def save_file(self, object_key: str, source_path: Path, content_type: str) -> None:
        self.client.upload_file(
            str(source_path),
            self.bucket_name,
            object_key,
            ExtraArgs={"ContentType": content_type},
        )

    def exists(self, object_key: str) -> bool:
        try:
            self.client.head_object(Bucket=self.bucket_name, Key=object_key)
        except self.client.exceptions.ClientError as exc:
            if exc.response.get("Error", {}).get("Code") in ("404", "NoSuchKey", "NotFound"):
                return False
            raise
        return True

    def delete(self, object_key: str) -> None:
        self.client.delete_object(Bucket=self.bucket_name, Key=object_key)

    def get_download_url(self, object_key, filename=None, content_type=None, public=False):
        if public and settings.s3_public_base_url:
            return f"{settings.s3_public_base_url.rstrip('/')}/{quote(object_key)}"
        params: dict[str, str] = {"Bucket": self.bucket_name, "Key": object_key}
        if filename:
            params["ResponseContentDisposition"] = f"inline; filename*=UTF-8''{quote(filename)}"
        if content_type:
            params["ResponseContentType"] = content_type
        return self.client.generate_presigned_url(
            "get_object", Params=params, ExpiresIn=settings.s3_presigned_expire_seconds
        )

    def get_upload_url(self, object_key, content_type, expires_in=600):
        return self.client.generate_presigned_url(
            "put_object",
            Params={"Bucket": self.bucket_name, "Key": object_key, "ContentType": content_type},
            ExpiresIn=expires_in,
        )


def get_storage_backend(provider: str | None = None) -> StorageBackend:
    """Backend for ``provider`` (an asset's ``storage_provider``) or the configured one."""
    provider = provider or settings.storage_backend
    if provider == "local":
        return LocalFileStore()
    if provider == "s3":
        return S3FileStore()
    raise RuntimeError(f"Proveedor de almacenamiento no soportado: {provider}")


def build_object_key(plantel_id: int | None, category: str, extension: str) -> str:
    """Server-generated key; the user's filename never reaches the disk path."""
    now = datetime.now(timezone.utc)
    tenant = plantel_id if plantel_id is not None else "global"
    ext = extension.lower().lstrip(".")
    return f"plantel_{tenant}/{category}/{now:%Y}/{now:%m}/{uuid.uuid4()}.{ext}"


def optimize_image(
    raw_bytes: bytes, max_dimension: int = 1440, quality: int = 78
) -> tuple[bytes, str, str]:
    """Fix EXIF rotation, downscale and re-encode to WebP.

    Returns ``(data, mime_type, extension)``. Raises ``ValueError`` if the bytes
    are not a valid JPEG/PNG/WebP image. Re-encoding also strips EXIF (GPS).
    """
    try:
        with Image.open(io.BytesIO(raw_bytes), formats=IMAGE_FORMATS) as img:
            img = ImageOps.exif_transpose(img)
            img.thumbnail((max_dimension, max_dimension), Image.Resampling.LANCZOS)
            has_alpha = "A" in img.getbands() or "transparency" in img.info
            if img.mode not in ("RGB", "RGBA"):
                img = img.convert("RGBA" if has_alpha else "RGB")
            out = io.BytesIO()
            img.save(out, format="WEBP", quality=quality, method=4)
    except Exception as exc:  # noqa: BLE001 - Pillow raises many types
        raise ValueError("La imagen está dañada o no es un formato válido.") from exc
    return out.getvalue(), "image/webp", "webp"
