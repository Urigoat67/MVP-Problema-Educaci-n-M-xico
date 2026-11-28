from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import require_roles
from app.models import Challenge, ChallengeResult, Grupo, Plantel, Rol, Usuario
from app.permissions import (
    ensure_can_view_group,
    ensure_can_view_user,
    is_independent,
    scope_plantel_id,
    visible_groups_filter,
)
from app.schemas import GroupDashboard, RankingRow, SchoolDashboard, StudentProfile
from app.services import analytics

router = APIRouter(prefix="/analytics", tags=["analytics"])

DbSession = Annotated[Session, Depends(get_db)]
Student = Annotated[Usuario, Depends(require_roles(Rol.ALUMNO))]
Staff = Annotated[Usuario, Depends(require_roles(Rol.ADMIN, Rol.DIRECTOR, Rol.DOCENTE))]


def _visible_groups(db: Session, current: Usuario, extra=None) -> list[Grupo]:
    if is_independent(current):  # no school: no groups, never a 403
        return []
    stmt = select(Grupo).where(Grupo.activo)
    clause = visible_groups_filter(current)
    if clause is not None:
        stmt = stmt.where(clause)
    if extra is not None:
        stmt = stmt.where(extra)
    return list(db.scalars(stmt).all())


def _suggested_challenge(db: Session, subject: str | None, done: set[int]) -> Challenge | None:
    """First pending challenge of the weakest subject (or any pending one)."""
    pending = [
        c for c in db.scalars(
            select(Challenge).where(Challenge.active, Challenge.plantel_id.is_(None)).order_by(Challenge.id)
        ).all()
        if c.id not in done
    ]
    return next((c for c in pending if subject in c.subjects), pending[0] if pending else None)


def _profile(db: Session, current: Usuario, student: Usuario) -> dict:
    groups = [g for g in student.grupos_alumno if g.activo and g.plantel_id == student.plantel_id]
    if current.id != student.id:
        visible = {g.id for g in _visible_groups(db, current)}
        groups = [g for g in groups if g.id in visible] or groups
    df = analytics.load(db, student_ids=[student.id])
    profile = analytics.student_profile(
        df, student, groups[0].nombre if groups else None, for_student=current.id == student.id
    )
    done = set(db.scalars(
        select(ChallengeResult.challenge_id).where(
            ChallengeResult.student_id == student.id,
            ChallengeResult.delivered,
            ChallengeResult.challenge_id.is_not(None),
        )
    ).all())
    profile["completed_challenges"] = sorted(done)
    profile["suggested_challenge"] = _suggested_challenge(db, profile["focus_subject"], done)
    return profile


@router.get("/students/me", response_model=StudentProfile)
def my_profile(db: DbSession, current: Student) -> dict:
    """Student dashboard: level, progress, strengths, goals and advice."""
    return _profile(db, current, current)


@router.get("/students/me/ranking", response_model=list[RankingRow])
def my_ranking(db: DbSession, current: Student, subject: str | None = None) -> list[dict]:
    """Position in the student's group. Classmates appear only with initials."""
    groups = _visible_groups(db, current)
    if not groups:
        return []
    group = min(groups, key=lambda g: g.id)
    students = [a for a in group.alumnos if a.activo]
    return analytics.ranking(analytics.load(db, group_ids=[group.id]), students, current.id, subject)


@router.get("/students/{student_id}", response_model=StudentProfile)
def student_profile(student_id: int, db: DbSession, current: Staff) -> dict:
    student = db.get(Usuario, student_id)
    if not student or student.rol != Rol.ALUMNO.value:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alumno no encontrado.")
    ensure_can_view_user(db, current, student)
    return _profile(db, current, student)


@router.get("/groups/{group_id}", response_model=GroupDashboard)
def group_dashboard(group_id: int, db: DbSession, current: Staff) -> dict:
    group = db.get(Grupo, group_id)
    if not group:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Grupo no encontrado.")
    ensure_can_view_group(db, current, group)
    return analytics.group_dashboard(db, group)


@router.get("/teacher", response_model=SchoolDashboard)
def teacher_dashboard(db: DbSession, current: Annotated[Usuario, Depends(require_roles(Rol.DOCENTE))]) -> dict:
    return analytics.school_dashboard(db, _visible_groups(db, current), "Mis grupos")


@router.get("/school", response_model=SchoolDashboard)
def school_dashboard(
    db: DbSession,
    current: Annotated[Usuario, Depends(require_roles(Rol.ADMIN, Rol.DIRECTOR))],
    plantel_id: int | None = None,
) -> dict:
    """Director: own plantel (``plantel_id`` ignored). Admin: ``plantel_id`` is required."""
    scoped = scope_plantel_id(current, plantel_id)
    plantel = db.get(Plantel, scoped) if scoped is not None else None
    if not plantel:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Plantel no encontrado.")
    groups = _visible_groups(db, current, Grupo.plantel_id == plantel.id)
    return analytics.school_dashboard(db, groups, plantel.nombre)
