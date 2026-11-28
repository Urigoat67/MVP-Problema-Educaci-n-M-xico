from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, UrlConstraints, computed_field, model_validator
from pydantic_core import Url

from app.config import settings
from app.models import MediaCategory, Rol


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


JOIN_CODE_PATTERN = r"^[A-Za-z0-9-]{4,32}$"


class PlantelCreate(PlantelBase):
    join_code: str | None = Field(default=None, pattern=JOIN_CODE_PATTERN)
    allow_self_registration: bool = True


class PlantelUpdate(BaseModel):
    nombre: str | None = Field(default=None, min_length=1, max_length=200)
    clave: str | None = Field(default=None, min_length=1, max_length=50)
    activo: bool | None = None
    allow_self_registration: bool | None = None


class PlantelOut(ORMModel, PlantelBase):
    id: int
    activo: bool
    join_code: str | None
    allow_self_registration: bool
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
    must_change_password: bool
    created_at: datetime


class MeOut(UserOut):
    school_name: str | None = None


# Registration --------------------------------------------------------------
Username = Annotated[str, Field(min_length=3, max_length=50, pattern=r"^[a-zA-Z0-9._-]+$")]
Password = Annotated[str, Field(min_length=8, max_length=128)]


class SchoolRegistration(BaseModel):
    school_name: str = Field(min_length=1, max_length=200)
    school_code: str = Field(min_length=3, max_length=50, pattern=r"^[A-Za-z0-9._-]+$")
    full_name: str = Field(min_length=1, max_length=200)
    username: Username
    email: EmailStr
    password: Password


class UserRegistration(BaseModel):
    full_name: str = Field(min_length=1, max_length=200)
    username: Username
    email: EmailStr | None = None
    password: Password
    role: Rol
    school_code: str = Field(min_length=3, max_length=50)
    group_id: int | None = None
    group_name: str | None = Field(default=None, min_length=1, max_length=100)


class IndependentRegistration(BaseModel):
    """Account without a school: email + password; name/username are derived."""

    email: EmailStr
    password: Password
    role: Literal["docente", "alumno"] = "alumno"
    full_name: str | None = Field(default=None, min_length=1, max_length=200)


class AuthResponse(Token):
    user: UserOut


class SchoolRegistrationOut(AuthResponse):
    plantel: PlantelOut


class PasswordChange(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: Password


class PasswordReset(BaseModel):
    user_ids: list[int] = Field(default_factory=list, max_length=1000)
    grupo_id: int | None = None


# Grupo ---------------------------------------------------------------------
class GrupoBase(BaseModel):
    nombre: str = Field(min_length=1, max_length=100)
    grado: str | None = Field(default=None, max_length=20)
    subject: str | None = Field(default=None, max_length=30)
    schedule: str | None = Field(default=None, max_length=30)


class GrupoCreate(GrupoBase):
    plantel_id: int
    docente_id: int | None = None


class GrupoUpdate(BaseModel):
    nombre: str | None = Field(default=None, min_length=1, max_length=100)
    grado: str | None = Field(default=None, max_length=20)
    subject: str | None = Field(default=None, max_length=30)
    schedule: str | None = Field(default=None, max_length=30)
    docente_id: int | None = None
    activo: bool | None = None


class GrupoOut(ORMModel, GrupoBase):
    id: int
    plantel_id: int
    docente_id: int | None
    activo: bool
    created_at: datetime
    student_count: int = 0


class StudentOut(ORMModel):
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
    media_asset_id: str | None = None  # play it via GET /media/{id}/url (signed URL)


class ClassReelOut(BaseModel):
    """A generated reel that belongs to a class: its video, a lesson's, or a student's."""

    reel_id: int
    title: str
    topic: str
    status: str
    duration: float | None
    source: Literal["class", "lesson", "student"]
    source_label: str
    author_name: str | None
    created_at: datetime
    video_url: str | None



# Media ---------------------------------------------------------------------
MediaVisibility = Literal["private", "plantel", "public"]
HttpsUrl = Annotated[Url, UrlConstraints(max_length=500, allowed_schemes=["https"])]


class MediaMetadata(BaseModel):
    category: MediaCategory
    visibility: MediaVisibility = "plantel"
    entity_type: str | None = Field(default=None, max_length=40)
    entity_id: str | None = Field(default=None, max_length=64)
    title: str | None = Field(default=None, max_length=200)
    notes_text: str | None = Field(default=None, max_length=1000)
    plantel_id: int | None = None  # honored only for admin


class ExternalLinkCreate(MediaMetadata):
    url: HttpsUrl
    mime_type: str = Field(default="text/html", max_length=100)


class PresignUploadRequest(MediaMetadata):
    filename: str = Field(min_length=1, max_length=255)
    content_type: str = Field(max_length=100)
    size_bytes: int = Field(gt=0)


class MediaAssetOut(ORMModel):
    id: str
    plantel_id: int | None
    owner_id: int | None
    category: str
    entity_type: str | None
    entity_id: str | None
    storage_provider: str
    original_filename: str
    mime_type: str
    size_bytes: int
    visibility: str
    title: str | None
    notes_text: str | None
    created_at: datetime

    @computed_field
    @property
    def dispatch_url(self) -> str:
        return f"{settings.api_v1_prefix}/media/{self.id}/file"


class PresignUploadOut(BaseModel):
    asset: MediaAssetOut
    upload_url: str
    method: str = "PUT"
    headers: dict[str, str]
    expires_in: int


class MediaUrlOut(BaseModel):
    asset_id: str
    provider: str
    url: str
    mime_type: str
    expires_in: int | None


# Challenges and evaluation ---------------------------------------------------
class ChallengeSummary(ORMModel):
    id: int
    slug: str
    title: str
    subjects: list[str]


class ChallengeExample(BaseModel):
    proposal: dict[str, str]
    question: str = ""


class ChallengeOut(ChallengeSummary):
    reading: str | None
    prompt: str
    statement: str
    examples: list[ChallengeExample]
    plantel_id: int | None = None  # None = shared bank
    created_by: int | None = None


class ChallengeCreate(BaseModel):
    """Teacher/director-authored challenge for their own school."""

    title: str = Field(min_length=3, max_length=120)
    subjects: list[str] = Field(min_length=1, max_length=4)
    prompt: str = Field(min_length=10, max_length=2600)
    reading: str | None = Field(default=None, max_length=4000)


class ProposalIn(BaseModel):
    challenge_id: int
    proposal: dict[str, str]
    question: str = Field(default="", max_length=600)

    @model_validator(mode="after")
    def _check_lengths(self) -> "ProposalIn":
        if any(len(v) > 1500 for v in self.proposal.values()):
            raise ValueError("Cada parte de la propuesta admite hasta 1500 caracteres.")
        return self


class HintIn(BaseModel):
    proposal: dict[str, str]


class PromptSection(BaseModel):
    title: str
    text: str


class EvaluationOut(BaseModel):
    scores: dict[str, int]
    observations: dict[str, str]
    strength: str
    next_step: str
    source: str
    result_id: int | None = None


# Results ---------------------------------------------------------------------
class ResultCreate(BaseModel):
    student_id: int
    group_id: int
    challenge_title: str = Field(min_length=1, max_length=120)
    subject: str = Field(min_length=1, max_length=30)
    period: str | None = Field(default=None, min_length=1, max_length=50)
    delivered: bool = True
    understanding: int | None = Field(default=None, ge=0, le=2)
    data: int | None = Field(default=None, ge=0, le=2)
    strategy: int | None = Field(default=None, ge=0, le=3)
    conclusion: int | None = Field(default=None, ge=0, le=3)

    @model_validator(mode="after")
    def _complete_rubric(self) -> "ResultCreate":
        values = (self.understanding, self.data, self.strategy, self.conclusion)
        if self.delivered and any(v is None for v in values):
            raise ValueError("Un reto entregado necesita los cuatro criterios de la rúbrica.")
        if not self.delivered and any(v is not None for v in values):
            raise ValueError("Un reto no entregado no lleva puntajes.")
        return self


class ResultOut(ORMModel):
    id: int
    student_id: int
    group_id: int
    challenge_id: int | None
    challenge_title: str
    subject: str
    period: str
    recorded_at: datetime
    delivered: bool
    understanding: int | None
    data: int | None
    strategy: int | None
    conclusion: int | None
    source: str


# Analytics -------------------------------------------------------------------
class Alert(BaseModel):
    type: str
    message: str


class PeriodPoint(BaseModel):
    period: str
    score: float | None
    participation: float
    delivered: int
    assigned: int


class Indicator(BaseModel):
    key: str
    name: str
    current: float | None
    initial: float | None


class StudentProfile(BaseModel):
    student_id: int
    name: str
    group: str | None
    score: float | None
    level: str
    participation: float
    trend: float | None
    risk: str
    periods: list[PeriodPoint]
    subjects: list[Indicator]
    skills: list[Indicator]
    strength: Indicator | None
    focus_area: Indicator | None
    focus_subject: str | None
    alerts: list[Alert]
    recommendations: list[str]
    goals: list[str]
    suggested_challenge: ChallengeSummary | None = None
    completed_challenges: list[int] = []


class StudentRow(BaseModel):
    student_id: int
    name: str
    group_id: int
    group: str
    score: float | None
    level: str
    participation: float
    trend: float | None
    risk: str
    focus_area: str | None
    alerts: list[Alert]


class GroupSummary(BaseModel):
    group_id: int
    name: str
    grade: str | None
    teacher: str | None
    students: int
    score: float | None
    level: str
    participation: float
    trend: float | None
    at_risk: int


class Overview(BaseModel):
    title: str
    students: int
    score: float | None
    level: str
    participation: float
    trend: float | None
    at_risk: int
    level_distribution: dict[str, int]
    periods: list[PeriodPoint]
    subjects: list[Indicator]
    skills: list[Indicator]
    strategy: str | None
    note: str


class GroupDashboard(Overview):
    group: GroupSummary
    rows: list[StudentRow]


class SchoolDashboard(Overview):
    groups: list[GroupSummary]
    priority: list[StudentRow]


class RankingRow(BaseModel):
    position: int
    name: str
    points: float
    me: bool


# Lessons and illustrative videos ---------------------------------------------
class LessonCreate(BaseModel):
    group_id: int
    title: str = Field(min_length=1, max_length=120)
    topic: str = Field(min_length=3, max_length=200)
    summary: str | None = Field(default=None, max_length=2000)
    level: str = Field(default="primaria", pattern=r"^(primaria|secundaria)$")


class LessonOut(ORMModel):
    id: int
    group_id: int
    title: str
    topic: str
    summary: str | None
    level: str
    created_at: datetime


class ContentVideoOut(BaseModel):
    content_type: str
    content_id: int
    title: str
    # none | pending | processing | ready | error | stale | expired
    status: str
    can_regenerate: bool
    video_title: str | None = None
    duration: float | None = None
    error: str | None = None
    # Signed, short-lived URL (works in <video src> without Authorization header).
    video_url: str | None = None
