from __future__ import annotations

import uuid
from datetime import datetime
from enum import Enum

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
    false,
    func,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class Rol(str, Enum):
    ADMIN = "admin"
    DIRECTOR = "director"
    DOCENTE = "docente"
    ALUMNO = "alumno"


class Plantel(Base):
    __tablename__ = "planteles"

    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(200))
    clave: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    activo: Mapped[bool] = mapped_column(Boolean, default=True)
    # Public code teachers/students use to self-register (e.g. "ESC-7X9K").
    join_code: Mapped[str | None] = mapped_column(String(32), unique=True, index=True)
    allow_self_registration: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=true()
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    usuarios: Mapped[list[Usuario]] = relationship(back_populates="plantel")
    grupos: Mapped[list[Grupo]] = relationship(back_populates="plantel")


class Usuario(Base):
    __tablename__ = "usuarios"
    __table_args__ = (Index("ix_usuarios_plantel_rol", "plantel_id", "rol"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    plantel_id: Mapped[int | None] = mapped_column(ForeignKey("planteles.id"), index=True)
    nombre_completo: Mapped[str] = mapped_column(String(200))
    username: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    email: Mapped[str | None] = mapped_column(String(200), unique=True)
    password_hash: Mapped[str] = mapped_column(String(200))
    rol: Mapped[str] = mapped_column(String(20), default=Rol.ALUMNO.value)
    activo: Mapped[bool] = mapped_column(Boolean, default=True)
    must_change_password: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false()
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    plantel: Mapped[Plantel | None] = relationship(back_populates="usuarios")
    grupos_docente: Mapped[list[Grupo]] = relationship(
        back_populates="docente", foreign_keys="Grupo.docente_id"
    )
    grupos_alumno: Mapped[list[Grupo]] = relationship(
        secondary="alumno_grupo", back_populates="alumnos"
    )


class Grupo(Base):
    __tablename__ = "grupos"
    __table_args__ = (Index("ix_grupos_plantel_nombre", "plantel_id", "nombre"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    plantel_id: Mapped[int] = mapped_column(ForeignKey("planteles.id"), index=True)
    docente_id: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id"), index=True)
    nombre: Mapped[str] = mapped_column(String(100))
    grado: Mapped[str | None] = mapped_column(String(20))
    # Class taught to the group (shown on the teacher's agenda).
    subject: Mapped[str | None] = mapped_column(String(30))
    schedule: Mapped[str | None] = mapped_column(String(30))
    activo: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    plantel: Mapped[Plantel] = relationship(back_populates="grupos")
    docente: Mapped[Usuario | None] = relationship(
        back_populates="grupos_docente", foreign_keys="Grupo.docente_id"
    )
    alumnos: Mapped[list[Usuario]] = relationship(
        secondary="alumno_grupo", back_populates="grupos_alumno"
    )

    @property
    def student_count(self) -> int:
        return sum(a.activo for a in self.alumnos)


class Reel(Base):
    __tablename__ = "reels"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id"), index=True)
    tema: Mapped[str] = mapped_column(String(200))
    nivel: Mapped[str] = mapped_column(String(20), default="primaria")
    titulo: Mapped[str] = mapped_column(String(200), default="")
    status: Mapped[str] = mapped_column(String(20), default="pending")
    file_path: Mapped[str | None] = mapped_column(String(300))
    duracion: Mapped[float | None] = mapped_column(Float)
    error: Mapped[str | None] = mapped_column(String(500))
    # file_path is legacy (pre media_assets); new reels also set it to the object key.
    media_asset_id: Mapped[str | None] = mapped_column(
        ForeignKey("media_assets.id", ondelete="SET NULL"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    media_asset: Mapped[MediaAsset | None] = relationship()


class AlumnoGrupo(Base):
    __tablename__ = "alumno_grupo"
    __table_args__ = (
        UniqueConstraint("alumno_id", "grupo_id", name="uq_alumno_grupo"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    alumno_id: Mapped[int] = mapped_column(
        ForeignKey("usuarios.id", ondelete="CASCADE"), index=True
    )
    grupo_id: Mapped[int] = mapped_column(
        ForeignKey("grupos.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class MediaCategory(str, Enum):
    CONTENT_PHOTO = "content_photo"
    STUDENT_NOTE = "student_note"
    SUBMISSION_ATTACHMENT = "submission_attachment"
    REEL_VIDEO = "reel_video"


class StorageProvider(str, Enum):
    LOCAL = "local"
    S3 = "s3"
    EXTERNAL_URL = "external_url"


class MediaAsset(Base):
    """Pointer + metadata for a stored file. Never holds the bytes themselves."""

    __tablename__ = "media_assets"
    __table_args__ = (
        Index("ix_media_assets_plantel_category", "plantel_id", "category"),
        Index("ix_media_assets_entity", "entity_type", "entity_id"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    plantel_id: Mapped[int | None] = mapped_column(
        ForeignKey("planteles.id", ondelete="CASCADE"), index=True
    )
    owner_id: Mapped[int | None] = mapped_column(
        ForeignKey("usuarios.id", ondelete="SET NULL"), index=True
    )
    category: Mapped[str] = mapped_column(String(40), index=True)
    entity_type: Mapped[str | None] = mapped_column(String(40))
    entity_id: Mapped[str | None] = mapped_column(String(64))
    storage_provider: Mapped[str] = mapped_column(
        String(20), default=StorageProvider.LOCAL.value
    )
    bucket: Mapped[str | None] = mapped_column(String(120))
    # Relative key (local/s3) or the URL itself (external_url). Not unique on
    # purpose: two teachers may link the same video; uuid keys never collide.
    object_key: Mapped[str] = mapped_column(String(500), index=True)
    original_filename: Mapped[str] = mapped_column(String(255))
    mime_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(default=0)
    visibility: Mapped[str] = mapped_column(String(20), default="plantel")
    title: Mapped[str | None] = mapped_column(String(200))
    notes_text: Mapped[str | None] = mapped_column(String(1000))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Challenge(Base):
    """Problem of the challenge bank.

    ``plantel_id`` NULL = shared bank (every plantel); otherwise authored by a
    teacher/director for their own school only.

    ``examples`` stores demo proposals with an already-solved evaluation so the
    demo works without an LLM key.
    """

    __tablename__ = "challenges"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(60), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(120))
    subjects: Mapped[list[str]] = mapped_column(JSON, default=list)
    reading: Mapped[str | None] = mapped_column(Text)
    prompt: Mapped[str] = mapped_column(Text)
    examples: Mapped[list[dict]] = mapped_column(JSON, default=list)
    active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    plantel_id: Mapped[int | None] = mapped_column(
        ForeignKey("planteles.id", ondelete="CASCADE"), index=True
    )
    created_by: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    @property
    def statement(self) -> str:
        return f"{self.reading}\n\n{self.prompt}" if self.reading else self.prompt


class ChallengeResult(Base):
    """A challenge assigned to a student and, if delivered, its rubric evaluation.

    Rubric: understanding (0-2), data (0-2), strategy (0-3), conclusion (0-3).
    ``delivered=False`` counts toward participation but not toward the score.
    """

    __tablename__ = "challenge_results"
    __table_args__ = (Index("ix_challenge_results_group_period", "group_id", "period"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(
        ForeignKey("usuarios.id", ondelete="CASCADE"), index=True
    )
    group_id: Mapped[int] = mapped_column(ForeignKey("grupos.id", ondelete="CASCADE"), index=True)
    challenge_id: Mapped[int | None] = mapped_column(
        ForeignKey("challenges.id", ondelete="SET NULL"), index=True
    )
    challenge_title: Mapped[str] = mapped_column(String(120))
    subject: Mapped[str] = mapped_column(String(30))
    period: Mapped[str] = mapped_column(String(50))
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    delivered: Mapped[bool] = mapped_column(Boolean, default=True)
    understanding: Mapped[int | None] = mapped_column(Integer)
    data: Mapped[int | None] = mapped_column(Integer)
    strategy: Mapped[int | None] = mapped_column(Integer)
    conclusion: Mapped[int | None] = mapped_column(Integer)
    source: Mapped[str] = mapped_column(String(20), default="teacher")  # teacher | ai | demo
    recorded_by: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Lesson(Base):
    """Lesson of a class (group). ``topic`` drives its illustrative video."""

    __tablename__ = "lessons"

    id: Mapped[int] = mapped_column(primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("grupos.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(120))
    topic: Mapped[str] = mapped_column(String(200))
    summary: Mapped[str | None] = mapped_column(Text)
    level: Mapped[str] = mapped_column(String(20), default="primaria")
    created_by: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id", ondelete="SET NULL"))
    active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class ContentVideo(Base):
    """Illustrative video of a challenge, class (group) or lesson.

    One row per content item: the reel is generated once and reused by every
    student. ``reel_id`` only changes when the video is regenerated.
    """

    __tablename__ = "content_videos"
    __table_args__ = (
        UniqueConstraint("content_type", "content_id", name="uq_content_videos_content"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    content_type: Mapped[str] = mapped_column(String(20))  # challenge | group | lesson
    content_id: Mapped[int] = mapped_column(Integer)
    reel_id: Mapped[int | None] = mapped_column(ForeignKey("reels.id", ondelete="SET NULL"))
    requested_by: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    reel: Mapped[Reel | None] = relationship()
