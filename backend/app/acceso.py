"""Reglas de visibilidad para datos de alumnos (menores de edad).

- admin: todo.
- director: su plantel.
- docente: solo los grupos que imparte y los alumnos inscritos en ellos.
- alumno: únicamente sus propios datos.
"""

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AlumnoGrupo, Grupo, Rol, Usuario

PROHIBIDO = HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No tienes acceso a estos datos.")


def puede_ver_grupo(current: Usuario, grupo: Grupo) -> bool:
    if current.rol == Rol.ADMIN.value:
        return True
    if current.rol == Rol.DIRECTOR.value:
        return grupo.plantel_id == current.plantel_id
    if current.rol == Rol.DOCENTE.value:
        return grupo.docente_id == current.id
    return False


def obtener_grupo_visible(db: Session, current: Usuario, grupo_id: int) -> Grupo:
    grupo = db.get(Grupo, grupo_id)
    if not grupo:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Grupo no encontrado.")
    if not puede_ver_grupo(current, grupo):
        raise PROHIBIDO
    return grupo


def puede_ver_alumno(db: Session, current: Usuario, alumno: Usuario) -> bool:
    if current.rol == Rol.ADMIN.value:
        return True
    if current.rol == Rol.ALUMNO.value:
        return current.id == alumno.id
    if current.rol == Rol.DIRECTOR.value:
        return alumno.plantel_id == current.plantel_id
    if current.rol == Rol.DOCENTE.value:
        return db.scalar(
            select(AlumnoGrupo.id)
            .join(Grupo, Grupo.id == AlumnoGrupo.grupo_id)
            .where(AlumnoGrupo.alumno_id == alumno.id, Grupo.docente_id == current.id)
            .limit(1)
        ) is not None
    return False


def obtener_alumno_visible(db: Session, current: Usuario, alumno_id: int) -> Usuario:
    alumno = db.get(Usuario, alumno_id)
    if not alumno or alumno.rol != Rol.ALUMNO.value:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alumno no encontrado.")
    if not puede_ver_alumno(db, current, alumno):
        raise PROHIBIDO
    return alumno
