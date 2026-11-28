from __future__ import annotations

from datetime import datetime
from enum import Enum

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    JSON,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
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

    id: Mapped[int] = mapped_column(primary_key=True)
    plantel_id: Mapped[int | None] = mapped_column(ForeignKey("planteles.id"), index=True)
    nombre_completo: Mapped[str] = mapped_column(String(200))
    username: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    email: Mapped[str | None] = mapped_column(String(200), unique=True)
    password_hash: Mapped[str] = mapped_column(String(200))
    rol: Mapped[str] = mapped_column(String(20), default=Rol.ALUMNO.value)
    activo: Mapped[bool] = mapped_column(Boolean, default=True)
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

    id: Mapped[int] = mapped_column(primary_key=True)
    plantel_id: Mapped[int] = mapped_column(ForeignKey("planteles.id"), index=True)
    docente_id: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id"), index=True)
    nombre: Mapped[str] = mapped_column(String(100))
    grado: Mapped[str | None] = mapped_column(String(20))
    materia: Mapped[str | None] = mapped_column(String(30))
    horario: Mapped[str | None] = mapped_column(String(30))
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
    def total_alumnos(self) -> int:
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
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Materia(str, Enum):
    MATEMATICAS = "Matemáticas"
    CIENCIAS = "Ciencias"
    LENGUA = "Lengua"


class Reto(Base):
    """Problema del banco. `ejemplos` guarda propuestas de demostración con su
    evaluación ya resuelta, para usar la demo sin clave del LLM."""

    __tablename__ = "retos"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(60), unique=True, index=True)
    titulo: Mapped[str] = mapped_column(String(120))
    materias: Mapped[list[str]] = mapped_column(JSON, default=list)
    lectura: Mapped[str | None] = mapped_column(Text)
    consigna: Mapped[str] = mapped_column(Text)
    ejemplos: Mapped[list[dict]] = mapped_column(JSON, default=list)
    activo: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    @property
    def enunciado(self) -> str:
        return f"{self.lectura}\n\n{self.consigna}" if self.lectura else self.consigna


class Resultado(Base):
    """Un reto asignado a un alumno y, si lo entregó, su evaluación por rúbrica.

    La rúbrica es la misma del front (`lib/classroom.ts`): comprensión (0-2),
    datos (0-2), operaciones (0-3) y conclusión (0-3); total máximo 10.
    Un registro con `entregado=False` cuenta para la participación pero no
    para el puntaje.
    """

    __tablename__ = "resultados"

    id: Mapped[int] = mapped_column(primary_key=True)
    alumno_id: Mapped[int] = mapped_column(
        ForeignKey("usuarios.id", ondelete="CASCADE"), index=True
    )
    grupo_id: Mapped[int] = mapped_column(
        ForeignKey("grupos.id", ondelete="CASCADE"), index=True
    )
    reto_id: Mapped[int | None] = mapped_column(ForeignKey("retos.id"), index=True)
    reto: Mapped[str] = mapped_column(String(100))
    materia: Mapped[str] = mapped_column(String(30), index=True)
    periodo: Mapped[str] = mapped_column(String(50), index=True)
    fecha: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    entregado: Mapped[bool] = mapped_column(Boolean, default=True)
    comprension: Mapped[int | None] = mapped_column(Integer)
    datos: Mapped[int | None] = mapped_column(Integer)
    operaciones: Mapped[int | None] = mapped_column(Integer)
    conclusion: Mapped[int | None] = mapped_column(Integer)
    fuente: Mapped[str] = mapped_column(String(20), default="docente")
    registrado_por: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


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
