from datetime import date, datetime
from typing import Annotated, Any, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    StringConstraints,
    model_validator,
)

from app.scoring import DEFAULT_WEIGHTS

Modality = Literal["remoto", "hibrido", "presencial"]
Contract = Literal["indefinido", "temporal", "practicas"]
Workday = Literal["completa", "parcial"]
Kind = Literal["education", "experience", "skill", "language"]
Stage = Literal[
    "nueva", "pendiente", "recomendada", "preparando", "enviada",
    "entrevista", "segunda_fase", "oferta", "rechazada", "descartada",
]  # fmt: skip


def _http_url(value: str) -> str:
    if not value.lower().startswith(("https://", "http://")):
        raise ValueError("La URL debe empezar por http:// o https://")
    return value


Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
Short = Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)]
Url = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000), AfterValidator(_http_url)]
Years = Annotated[float, Field(ge=0, le=60)]
Money = Annotated[int, Field(ge=0, le=1_000_000)]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)


class Credentials(Strict):
    email: EmailStr
    password: Annotated[str, Field(min_length=12, max_length=128)]


class PasswordIn(Strict):
    password: Annotated[str, Field(max_length=128)]


class PasswordChange(Strict):
    current: Annotated[str, Field(max_length=128)]
    new: Annotated[str, Field(min_length=12, max_length=128)]


class SessionOut(BaseModel):
    setup_needed: bool
    email: str | None = None
    csrf_token: str | None = None


class ProfileItemIn(Strict):
    kind: Kind
    name: Name
    level: Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)] = ""
    years: Years | None = None
    completed: bool = True
    detail: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] = ""


class ProfileData(Strict):
    full_name: Annotated[str, StringConstraints(strip_whitespace=True, max_length=160)] = ""
    headline: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] = ""
    city: Short = ""
    contact: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] = ""
    summary: Annotated[str, StringConstraints(strip_whitespace=True, max_length=4000)] = ""
    items: Annotated[list[ProfileItemIn], Field(max_length=200)] = []


class PreferencesData(Strict):
    locations: Annotated[list[Name], Field(max_length=50)] = []
    modalities: list[Modality] = []
    contracts: list[Contract] = []
    workdays: list[Workday] = []
    sectors: Annotated[list[Name], Field(max_length=30)] = []
    salary_min: Money | None = None
    weights: dict[str, Annotated[int, Field(ge=0, le=100)]] = DEFAULT_WEIGHTS

    @model_validator(mode="after")
    def check_weights(self) -> "PreferencesData":
        if set(self.weights) != set(DEFAULT_WEIGHTS):
            raise ValueError("Faltan o sobran criterios de peso")
        if sum(self.weights.values()) != 100:
            raise ValueError("Los pesos deben sumar 100")
        return self


class AccessibilityData(Strict):
    text: Annotated[str, StringConstraints(strip_whitespace=True, max_length=4000)] = ""


class RequirementData(Strict):
    kind: Kind
    name: Name
    level: Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)] = ""
    years: Years | None = None
    mandatory: bool = True
    blocking: bool = False

    @model_validator(mode="after")
    def blocking_is_mandatory(self) -> "RequirementData":
        if self.blocking and not self.mandatory:
            raise ValueError("Un requisito excluyente debe ser obligatorio")
        return self


class JobIn(Strict):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=200)]
    company: Annotated[str, StringConstraints(strip_whitespace=True, max_length=160)] = ""
    location: Short = ""
    modality: Modality | None = None
    contract: Contract | None = None
    workday: Workday | None = None
    sector: Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)] | None = None
    salary_min: Money | None = None
    salary_max: Money | None = None
    description: Annotated[str, StringConstraints(strip_whitespace=True, max_length=30_000)] = ""
    source: Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)] = "Manual"
    url: Url | None = None
    closes_at: date | None = None
    requirements: Annotated[list[RequirementData], Field(max_length=100)] = []

    @model_validator(mode="after")
    def check_salary(self) -> "JobIn":
        if self.salary_min and self.salary_max and self.salary_min > self.salary_max:
            raise ValueError("El salario mínimo no puede superar al máximo")
        return self


class AiSettingsData(Strict):
    provider: Literal["none", "ollama", "openai"] = "none"
    extract_model: Short = ""
    write_model: Short = ""
    external_consent: bool = False


DocumentKind = Literal["cv", "letter", "message", "answer"]
Question = Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)]


class GenerateIn(Strict):
    kind: DocumentKind
    use_ai: bool = False
    question: Question = ""

    @model_validator(mode="after")
    def answer_needs_question(self) -> "GenerateIn":
        if self.kind == "answer" and not self.question:
            raise ValueError("Escribe la pregunta que quieres responder")
        return self


class DocumentIn(Strict):
    kind: DocumentKind
    content: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=30_000)]
    question: Question = ""


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    kind: str
    question: str
    content: str
    origin: str
    model: str
    created_at: datetime


class ExtractIn(Strict):
    use_ai: bool = False
    title: Annotated[str, StringConstraints(max_length=200)] = ""
    description: Annotated[str, StringConstraints(max_length=30_000)] = ""


class StageIn(Strict):
    stage: Stage
    applied_at: date | None = None


class NoteIn(Strict):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]


class JobSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    company: str
    location: str
    modality: str | None
    contract: str | None
    workday: str | None
    sector: str | None
    salary_min: int | None
    salary_max: int | None
    source: str
    url: str | None
    closes_at: date | None
    stage: str
    applied_at: date | None
    score: int | None
    coverage: int
    score_detail: dict[str, Any]
    created_at: datetime


class EventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    kind: str
    from_stage: str | None
    to_stage: str | None
    text: str
    created_at: datetime


class JobDetail(JobSummary):
    description: str
    requirements: list[RequirementData]
    events: list[EventOut]
