from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.deps import get_current_user
from app.models import AlumnoGrupo, Challenge, ChallengeResult, Grupo, Rol, Usuario
from app.schemas import EvaluationOut, HintIn, PromptSection, ProposalIn
from app.services import evaluation

router = APIRouter(prefix="/evaluations", tags=["evaluations"])

DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[Usuario, Depends(get_current_user)]


def _challenge(db: Session, challenge_id: int) -> Challenge:
    challenge = db.get(Challenge, challenge_id)
    if not challenge or not challenge.active:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reto no encontrado.")
    return challenge


def _student_group_id(db: Session, student: Usuario) -> int | None:
    """First active group of the student inside his own plantel."""
    return db.scalar(
        select(Grupo.id)
        .join(AlumnoGrupo, AlumnoGrupo.grupo_id == Grupo.id)
        .where(AlumnoGrupo.alumno_id == student.id, Grupo.activo, Grupo.plantel_id == student.plantel_id)
        .order_by(Grupo.id)
        .limit(1)
    )


@router.post("/prompt", response_model=list[PromptSection])
def preview_prompt(payload: ProposalIn, db: DbSession, current: CurrentUser) -> list[dict]:
    """The prompt that will be sent to the AI, shown to teach how a prompt is built."""
    individual = current.rol == Rol.ALUMNO.value
    return evaluation.prompt_sections(_challenge(db, payload.challenge_id), payload.proposal, payload.question, individual)


@router.post("/hint")
def get_hint(payload: HintIn, current: CurrentUser) -> dict:
    return {"hint": evaluation.hint(payload.proposal)}


@router.post("", response_model=EvaluationOut)
def evaluate(payload: ProposalIn, db: DbSession, current: CurrentUser) -> dict:
    """Evaluate a proposal. When a student sends it, the result is stored in his history.

    Students never post scores directly: this is the only way their results are recorded.
    """
    challenge = _challenge(db, payload.challenge_id)
    is_student = current.rol == Rol.ALUMNO.value
    try:
        result = evaluation.evaluate(challenge, payload.proposal, payload.question, individual=is_student)
    except evaluation.EvaluationUnavailable as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)

    group_id = _student_group_id(db, current) if is_student else None
    if group_id is not None:
        record = ChallengeResult(
            student_id=current.id, group_id=group_id, challenge_id=challenge.id,
            challenge_title=challenge.title, subject=challenge.subjects[0], period=settings.current_period,
            delivered=True, source=result["source"], recorded_by=current.id, **result["scores"],
        )
        db.add(record)
        db.commit()
        result["result_id"] = record.id
    return result
