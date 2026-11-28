import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db, init_db, startup_lock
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
