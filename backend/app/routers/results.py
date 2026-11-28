from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.deps import get_current_user, require_roles
from app.models import AlumnoGrupo, ChallengeResult, Grupo, Rol, Usuario
from app.permissions import (
    ensure_can_manage_group,
    ensure_can_view_group,
    ensure_can_view_user,
    get_plantel_member,
)
from app.schemas import ResultCreate, ResultOut

router = APIRouter(prefix="/results", tags=["results"])

DbSession = Annotated[Session, Depends(get_db)]
Staff = Annotated[Usuario, Depends(require_roles(Rol.ADMIN, Rol.DIRECTOR, Rol.DOCENTE))]

BAD_STUDENT = "El alumno no pertenece a ese grupo."


def _group(db: Session, group_id: int) -> Grupo:
    group = db.get(Grupo, group_id)
    if not group:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Grupo no encontrado.")
    return group


@router.post("", response_model=ResultOut, status_code=status.HTTP_201_CREATED)
def record_result(payload: ResultCreate, db: DbSession, current: Staff) -> ChallengeResult:
    """Teacher (own groups), director (own plantel) or admin records a rubric evaluation."""
    group = _group(db, payload.group_id)
    ensure_can_manage_group(current, group)
    student = get_plantel_member(db, payload.student_id, group.plantel_id, Rol.ALUMNO, BAD_STUDENT)
    enrolled = db.scalar(
        select(AlumnoGrupo.id).where(AlumnoGrupo.alumno_id == student.id, AlumnoGrupo.grupo_id == group.id)
    )
    if enrolled is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=BAD_STUDENT)

    result = ChallengeResult(
        student_id=student.id,
        group_id=group.id,
        challenge_title=payload.challenge_title,
        subject=payload.subject,
        period=payload.period or settings.current_period,
        delivered=payload.delivered,
        understanding=payload.understanding,
        data=payload.data,
        strategy=payload.strategy,
        conclusion=payload.conclusion,
        source="teacher",
        recorded_by=current.id,
    )
    db.add(result)
    db.commit()
    db.refresh(result)
    return result


@router.get("", response_model=list[ResultOut])
def list_results(
    db: DbSession,
    current: Annotated[Usuario, Depends(get_current_user)],
    student_id: int | None = None,
    group_id: int | None = None,
) -> list[ChallengeResult]:
    """Students see their own results; staff must filter by a visible student or group."""
    if current.rol == Rol.ALUMNO.value:
        student_id = current.id
    elif student_id is None and group_id is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Filtra por student_id o group_id.")

    stmt = select(ChallengeResult).order_by(ChallengeResult.recorded_at.desc())
    if student_id is not None:
        student = db.get(Usuario, student_id)
        if not student:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alumno no encontrado.")
        ensure_can_view_user(db, current, student)
        stmt = stmt.where(ChallengeResult.student_id == student_id)
    if group_id is not None:
        ensure_can_view_group(db, current, _group(db, group_id))
        stmt = stmt.where(ChallengeResult.group_id == group_id)
    return list(db.scalars(stmt).all())
