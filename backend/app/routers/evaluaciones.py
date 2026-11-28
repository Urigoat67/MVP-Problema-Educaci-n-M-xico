from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.deps import get_current_user
from app.models import AlumnoGrupo, Resultado, Reto, Rol, Usuario
from app.schemas import EvaluacionOut, PistaIn, PropuestaIn, Seccion
from app.services import evaluacion

router = APIRouter(prefix="/evaluaciones", tags=["evaluaciones"])


def _reto(db: Session, reto_id: int) -> Reto:
    reto = db.get(Reto, reto_id)
    if not reto or not reto.activo:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Reto no encontrado.")
    return reto


@router.post("/prompt", response_model=list[Seccion])
def vista_previa(
    payload: PropuestaIn,
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[Usuario, Depends(get_current_user)],
) -> list[dict]:
    """El prompt que se enviará a la IA, para enseñar cómo se construye."""
    individual = current.rol == Rol.ALUMNO.value
    return evaluacion.secciones_prompt(_reto(db, payload.reto_id), payload.propuesta, payload.pregunta, individual)


@router.post("/pista")
def pedir_pista(payload: PistaIn, current: Annotated[Usuario, Depends(get_current_user)]) -> dict:
    return {"pista": evaluacion.pista(payload.propuesta)}


@router.post("", response_model=EvaluacionOut)
def evaluar(
    payload: PropuestaIn,
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[Usuario, Depends(get_current_user)],
) -> dict:
    """Evalúa una propuesta. Si la envía un alumno, el resultado queda en su historial."""
    reto = _reto(db, payload.reto_id)
    es_alumno = current.rol == Rol.ALUMNO.value
    try:
        resultado = evaluacion.evaluar(reto, payload.propuesta, payload.pregunta, individual=es_alumno)
    except evaluacion.EvaluacionNoDisponible as exc:
        raise HTTPException(exc.status, exc.mensaje)

    if es_alumno:
        grupo_id = db.scalar(select(AlumnoGrupo.grupo_id).where(AlumnoGrupo.alumno_id == current.id).limit(1))
        if grupo_id is not None:
            registro = Resultado(
                alumno_id=current.id, grupo_id=grupo_id, reto_id=reto.id, reto=reto.titulo,
                materia=reto.materias[0], periodo=settings.periodo_actual, entregado=True,
                fuente=resultado["fuente"], registrado_por=current.id, **resultado["puntajes"],
            )
            db.add(registro)
            db.commit()
            resultado["resultado_id"] = registro.id
    return resultado
