import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException
from sqlalchemy import text, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import settings
from app.db import SessionLocal, get_db, init_db, startup_lock
from app.models import Reel
from app.routers import (
    analytics,
    auth,
    challenges,
    evaluations,
    grupos,
    lessons,
    media,
    planteles,
    reels,
    results,
    users,
    videos,
)
from app.services.storage import get_storage_backend


def release_interrupted_reels() -> int:
    """Reels render inside this process: after a restart nobody is rendering them.

    Mark the ones left as pending/processing as failed so the UI offers
    "Intentar de nuevo" right away instead of waiting forever.
    """
    with SessionLocal() as db:
        result = db.execute(
            update(Reel)
            .where(Reel.status.in_(("pending", "processing")))
            .values(status="error", error="La generación se interrumpió por un reinicio del servidor.")
        )
        db.commit()
        return result.rowcount or 0


def bootstrap() -> None:
    """Create schema and seed demo data, safe when several replicas start at once."""
    from app.seed import seed

    with startup_lock():
        try:
            init_db()
            seed()
        except IntegrityError:
            # A peer without the lock (older image) won the race: its rows exist now.
            init_db()
            seed()
        release_interrupted_reels()


@asynccontextmanager
async def lifespan(app: FastAPI):
    bootstrap()
    yield


app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition", "X-Import-Created", "X-Import-Errors"],
)


@app.get("/health", tags=["system"])
def health() -> dict:
    """Liveness: the process answers. No I/O."""
    return {"status": "ok"}


def _storage_ready() -> bool:
    if settings.storage_backend == "local":
        media_dir = Path(settings.media_dir)
        try:
            media_dir.mkdir(parents=True, exist_ok=True)
        except OSError:
            return False
        return os.access(media_dir, os.W_OK)
    try:
        get_storage_backend()  # validates config (bucket, credentials, boto3)
    except RuntimeError:
        return False
    return True


@app.get("/ready", tags=["system"])
def ready(db: Annotated[Session, Depends(get_db)]) -> JSONResponse:
    """Readiness: database answers ``SELECT 1`` and storage is usable."""
    try:
        db.execute(text("SELECT 1"))
        database = "ok"
    except SQLAlchemyError:
        database = "error"
    storage = "ok" if _storage_ready() else "error"
    is_ready = database == "ok" and storage == "ok"
    return JSONResponse(
        status_code=200 if is_ready else 503,
        content={
            "status": "ready" if is_ready else "unavailable",
            "database": database,
            "storage": storage,
            "storage_provider": settings.storage_backend,
        },
    )


api_prefix = settings.api_v1_prefix
app.include_router(auth.router, prefix=api_prefix)
app.include_router(users.router, prefix=api_prefix)
app.include_router(planteles.router, prefix=api_prefix)
app.include_router(grupos.router, prefix=api_prefix)
app.include_router(reels.router, prefix=api_prefix)
app.include_router(media.router, prefix=api_prefix)
app.include_router(challenges.router, prefix=api_prefix)
app.include_router(evaluations.router, prefix=api_prefix)
app.include_router(results.router, prefix=api_prefix)
app.include_router(analytics.router, prefix=api_prefix)
app.include_router(lessons.router, prefix=api_prefix)
app.include_router(videos.router, prefix=api_prefix)


class _FrontendFiles(StaticFiles):
    """Next.js static export: directory index.html for routes, its 404.html otherwise."""

    async def get_response(self, path: str, scope):  # type: ignore[override]
        try:
            return await super().get_response(path, scope)
        except StarletteHTTPException as exc:
            not_found = Path(self.directory or "") / "404.html"
            if exc.status_code == 404 and not_found.is_file():
                return FileResponse(not_found, status_code=404, media_type="text/html")
            raise


def mount_frontend(application: FastAPI, directory: str | None) -> bool:
    """Serve the built front from ``directory`` at "/". Call after every API router."""
    if not directory or not Path(directory).is_dir():
        return False
    application.mount("/", _FrontendFiles(directory=directory, html=True), name="frontend")
    return True


mount_frontend(app, settings.frontend_dir)
