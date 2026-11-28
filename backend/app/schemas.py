from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator

from app.models import Materia, Rol


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# Auth ----------------------------------------------------------------------
class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


# Plantel -------------------------------------------------------------------
class PlantelBase(BaseModel):
    nombre: str = Field(min_length=1, max_length=200)
    clave: str = Field(min_length=1, max_length=50)


class PlantelCreate(PlantelBase):
    pass


class PlantelUpdate(BaseModel):
    nombre: str | None = Field(default=None, min_length=1, max_length=200)
    clave: str | None = Field(default=None, min_length=1, max_length=50)
    activo: bool | None = None


class PlantelOut(ORMModel, PlantelBase):
    id: int
    activo: bool
    created_at: datetime


# Usuario -------------------------------------------------------------------
class UserBase(BaseModel):
    nombre_completo: str = Field(min_length=1, max_length=200)
    username: str = Field(min_length=3, max_length=50, pattern=r"^[a-zA-Z0-9._-]+$")
    email: EmailStr | None = None
    rol: Rol


class UserCreate(UserBase):
    password: str = Field(min_length=8, max_length=128)
    plantel_id: int | None = None


class UserUpdate(BaseModel):
    nombre_completo: str | None = Field(default=None, min_length=1, max_length=200)
    email: EmailStr | None = None
    password: str | None = Field(default=None, min_length=8, max_length=128)
    rol: Rol | None = None
    activo: bool | None = None


class UserOut(ORMModel, UserBase):
    id: int
    plantel_id: int | None
    activo: bool
    created_at: datetime


class MeOut(UserOut):
    plantel_nombre: str | None = None


# Grupo ---------------------------------------------------------------------
class GrupoBase(BaseModel):
    nombre: str = Field(min_length=1, max_length=100)
    grado: str | None = Field(default=None, max_length=20)
    materia: str | None = Field(default=None, max_length=30)
    horario: str | None = Field(default=None, max_length=30)


class GrupoCreate(GrupoBase):
    plantel_id: int
    docente_id: int | None = None


class GrupoUpdate(BaseModel):
    nombre: str | None = Field(default=None, min_length=1, max_length=100)
    grado: str | None = Field(default=None, max_length=20)
    materia: str | None = Field(default=None, max_length=30)
    horario: str | None = Field(default=None, max_length=30)
    docente_id: int | None = None
    activo: bool | None = None


class GrupoOut(ORMModel, GrupoBase):
    id: int
    plantel_id: int
    docente_id: int | None
    activo: bool
    created_at: datetime
    total_alumnos: int = 0


class AlumnoOut(ORMModel):
    id: int
    nombre_completo: str


# Reel ----------------------------------------------------------------------
class ReelCreate(BaseModel):
    tema: str = Field(min_length=2, max_length=200)
    nivel: str = Field(default="primaria", pattern=r"^(primaria|secundaria)$")


class ReelOut(ORMModel):
    id: int
    tema: str
    nivel: str
    titulo: str
    status: str
    duracion: float | None
    error: str | None
    created_at: datetime



# Resultado -----------------------------------------------------------------
class ResultadoCreate(BaseModel):
    alumno_id: int | None = None
    grupo_id: int | None = None
    reto: str = Field(min_length=1, max_length=100)
    materia: Materia
    periodo: str | None = Field(default=None, min_length=1, max_length=50)
    entregado: bool = True
    comprension: int | None = Field(default=None, ge=0, le=2)
    datos: int | None = Field(default=None, ge=0, le=2)
    operaciones: int | None = Field(default=None, ge=0, le=3)
    conclusion: int | None = Field(default=None, ge=0, le=3)

    @model_validator(mode="after")
    def _rubrica_completa(self) -> "ResultadoCreate":
        valores = (self.comprension, self.datos, self.operaciones, self.conclusion)
        if self.entregado and any(v is None for v in valores):
            raise ValueError("Un reto entregado necesita los cuatro criterios de la rúbrica.")
        if not self.entregado and any(v is not None for v in valores):
            raise ValueError("Un reto no entregado no lleva puntajes.")
        return self


class ResultadoOut(ORMModel):
    id: int
    alumno_id: int
    grupo_id: int
    reto: str
    materia: str
    periodo: str
    fecha: datetime
    entregado: bool
    comprension: int | None
    datos: int | None
    operaciones: int | None
    conclusion: int | None
    fuente: str


# Analítica -----------------------------------------------------------------
class Alerta(BaseModel):
    tipo: str
    mensaje: str


class PuntoPeriodo(BaseModel):
    periodo: str
    puntaje: float | None
    participacion: float
    entregados: int
    asignados: int


class Indicador(BaseModel):
    clave: str
    nombre: str
    actual: float | None
    inicial: float | None


class PerfilAlumno(BaseModel):
    alumno_id: int
    nombre: str
    grupo: str | None
    puntaje: float | None
    nivel: str
    participacion: float
    tendencia: float | None
    riesgo: str
    periodos: list[PuntoPeriodo]
    materias: list[Indicador]
    habilidades: list[Indicador]
    fortaleza: Indicador | None
    area_de_mejora: Indicador | None
    materia_a_reforzar: str | None
    alertas: list[Alerta]
    recomendaciones: list[str]
    metas: list[str]
    reto_sugerido: "RetoResumen | None" = None
    retos_completados: list[int] = []


class FilaAlumno(BaseModel):
    alumno_id: int
    nombre: str
    grupo_id: int
    grupo: str
    puntaje: float | None
    nivel: str
    participacion: float
    tendencia: float | None
    riesgo: str
    area_de_mejora: str | None
    alertas: list[Alerta]


class ResumenGrupo(BaseModel):
    grupo_id: int
    nombre: str
    grado: str | None
    docente: str | None
    alumnos: int
    puntaje: float | None
    nivel: str
    participacion: float
    tendencia: float | None
    en_riesgo: int


class Panorama(BaseModel):
    """Bloque común a los tableros de grupo, docente y plantel."""

    titulo: str
    alumnos: int
    puntaje: float | None
    nivel: str
    participacion: float
    tendencia: float | None
    en_riesgo: int
    distribucion_niveles: dict[str, int]
    periodos: list[PuntoPeriodo]
    materias: list[Indicador]
    habilidades: list[Indicador]
    estrategia: str | None
    nota: str


class TableroGrupo(Panorama):
    grupo: ResumenGrupo
    filas: list[FilaAlumno]


class TableroEscuela(Panorama):
    grupos: list[ResumenGrupo]
    prioritarios: list[FilaAlumno]


class FilaClasificacion(BaseModel):
    posicion: int
    nombre: str
    puntos: float
    yo: bool


# Retos y evaluación --------------------------------------------------------
class RetoResumen(ORMModel):
    id: int
    slug: str
    titulo: str
    materias: list[str]


class EjemploOut(BaseModel):
    propuesta: dict[str, str]
    pregunta: str = ""


class RetoOut(RetoResumen):
    lectura: str | None
    consigna: str
    enunciado: str
    ejemplos: list[EjemploOut]


Propuesta = dict[str, str]


class PropuestaIn(BaseModel):
    reto_id: int
    propuesta: Propuesta
    pregunta: str = Field(default="", max_length=600)

    @model_validator(mode="after")
    def _longitudes(self) -> "PropuestaIn":
        if any(len(v) > 1500 for v in self.propuesta.values()):
            raise ValueError("Cada parte de la propuesta admite hasta 1500 caracteres.")
        return self


class PistaIn(BaseModel):
    propuesta: Propuesta


class Seccion(BaseModel):
    titulo: str
    texto: str


class EvaluacionOut(BaseModel):
    puntajes: dict[str, int]
    observaciones: dict[str, str]
    acierto: str
    siguiente_paso: str
    fuente: str
    resultado_id: int | None = None


PerfilAlumno.model_rebuild()
