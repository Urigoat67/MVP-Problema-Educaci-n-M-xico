from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_current_user, require_roles
from app.models import Grupo, Lesson, Rol, Usuario
from app.permissions import ensure_can_manage_group, ensure_can_view_group, is_independent, visible_groups_filter
from app.schemas import LessonCreate, LessonOut

router = APIRouter(prefix="/lessons", tags=["lessons"])

DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[Usuario, Depends(get_current_user)]
Staff = Annotated[Usuario, Depends(require_roles(Rol.ADMIN, Rol.DIRECTOR, Rol.DOCENTE))]


def _group(db: Session, group_id: int) -> Grupo:
    group = db.get(Grupo, group_id)
    if not group:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Grupo no encontrado.")
    return group


@router.get("", response_model=list[LessonOut])
def list_lessons(db: DbSession, current: CurrentUser, group_id: int | None = None) -> list[Lesson]:
    """Lessons of the groups ``current`` can see (student: his classes)."""
    if is_independent(current):
        return []
    stmt = select(Lesson).join(Grupo, Grupo.id == Lesson.group_id).where(Lesson.active, Grupo.activo)
    clause = visible_groups_filter(current)
    if clause is not None:
        stmt = stmt.where(clause)
    if group_id is not None:
        ensure_can_view_group(db, current, _group(db, group_id))
        stmt = stmt.where(Lesson.group_id == group_id)
    return list(db.scalars(stmt.order_by(Lesson.group_id, Lesson.id)).all())


@router.post("", response_model=LessonOut, status_code=status.HTTP_201_CREATED)
def create_lesson(payload: LessonCreate, db: DbSession, current: Staff) -> Lesson:
    """Teacher (own groups), director (own plantel) or admin."""
    group = _group(db, payload.group_id)
    ensure_can_manage_group(current, group)
    lesson = Lesson(
        group_id=group.id, title=payload.title.strip(), topic=payload.topic.strip(),
        summary=payload.summary, level=payload.level, created_by=current.id,
    )
    db.add(lesson)
    db.commit()
    db.refresh(lesson)
    return lesson


@router.delete("/{lesson_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_lesson(lesson_id: int, db: DbSession, current: Staff) -> Response:
    """Soft delete: the lesson (and its video link) stop being listed."""
    lesson = db.get(Lesson, lesson_id)
    if not lesson or not lesson.active:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lección no encontrada.")
    ensure_can_manage_group(current, _group(db, lesson.group_id))
    lesson.active = False
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
