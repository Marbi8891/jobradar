"""Compatibilidad 0-100. Funciones puras y deterministas: mismos datos, misma nota.

- Cada criterio vale de 0 a 1. Dentro de un criterio, un requisito obligatorio pesa 1 y uno deseable 0,4.
- Un criterio sin datos no puntúa: su peso se reparte y baja la cobertura.
- Con menos del 50 % de cobertura no se da nota: sería engañosa.
- Un obligatorio incumplido limita la nota a 74; uno excluyente que no se
  cumpla del todo, a 49.
"""

from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from typing import Any, Protocol

from app import text as t

DEFAULT_WEIGHTS = {
    "education": 15, "experience": 25, "skills": 25, "languages": 10,
    "location": 10, "modality": 10, "salary": 5,
}  # fmt: skip
DESIRABLE_WEIGHT = 0.4
RECOMMENDED, REVIEW = 75, 50
MIN_COVERAGE = 50
CAP_MANDATORY, CAP_BLOCKING = 74, 49
IN_PROGRESS = 0.5


class ItemLike(Protocol):
    kind: Any
    name: Any
    level: Any
    years: Any
    completed: Any


class RequirementLike(Protocol):
    kind: Any
    name: Any
    level: Any
    years: Any
    mandatory: Any
    blocking: Any


@dataclass
class Prefs:
    locations: list[str]
    modalities: list[str]
    contracts: list[str]
    workdays: list[str]
    salary_min: int | None
    weights: dict[str, int]


@dataclass
class Offer:
    location: str
    modality: str | None
    contract: str | None
    workday: str | None
    salary_max: int | None
    requirements: Sequence[RequirementLike]


@dataclass
class Check:
    name: str
    value: float | None  # None: no se puede comprobar con los datos del perfil
    mandatory: bool
    blocking: bool
    reason: str


@dataclass
class Criterion:
    key: str
    weight: int
    value: float | None
    reason: str = ""
    checks: list[Check] = field(default_factory=list)


@dataclass
class Result:
    score: int | None
    coverage: int
    verdict: str
    cap: int | None
    criteria: list[Criterion]
    warnings: list[str]

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _skill(req: RequirementLike, items: list[ItemLike]) -> tuple[float | None, str]:
    canonical = t.find_all(req.name, t.SKILLS)
    wanted = {*canonical, *(i for c in canonical for i in t.IMPLIED_BY.get(c, ()))}
    for item in items:
        if t.normalize(item.name) == t.normalize(req.name) or wanted & set(t.find_all(item.name, t.SKILLS)):
            return 1, f"Lo tienes: {item.name}"
    return 0, "No aparece en tu perfil"


def _language(req: RequirementLike, items: list[ItemLike]) -> tuple[float | None, str]:
    item = next((i for i in items if t.normalize(i.name) == t.normalize(req.name)), None)
    if item is None:
        return 0, "No aparece en tu perfil"
    need, have = t.LEVELS.get(req.level.upper()), t.LEVELS.get(item.level.upper())
    if need is None:
        return 1, f"Tu nivel: {item.level or 'sin indicar'}"
    if have is None:
        return None, "Indica tu nivel en el perfil"
    if have >= need:
        return 1, f"Piden {req.level} y tienes {item.level}"
    return (0.5 if need - have == 1 else 0), f"Piden {req.level} y tienes {item.level}"


def _education(req: RequirementLike, items: list[ItemLike]) -> tuple[float | None, str]:
    if req.name in t.EDUCATION_LEVELS:
        rank = t.EDUCATION_LEVELS[req.name][0]
        matches = [i for i in items if i.level in t.EDUCATION_LEVELS and t.EDUCATION_LEVELS[i.level][0] >= rank]
    else:
        wanted = set(t.find_all(req.name, t.DEGREES))
        matches = [
            i for i in items
            if t.normalize(i.name) == t.normalize(req.name) or wanted & set(t.find_all(i.name, t.DEGREES))
        ]  # fmt: skip
    if not matches:
        return 0, "No aparece en tu perfil"
    best = max(matches, key=lambda i: bool(i.completed))
    return (1, f"La tienes: {best.name}") if best.completed else (IN_PROGRESS, f"En curso: {best.name}")


def _family(sectors: list[str]) -> set[str]:
    return {s for f in t.FAMILIES if f & set(sectors) for s in f}


def _experience(req: RequirementLike, items: list[ItemLike]) -> tuple[float | None, str]:
    if req.years == 0:
        return 1, "No piden experiencia"
    family = _family(t.find_all(req.name, t.SECTORS))
    related = [i for i in items if not family or family & set(t.find_all(i.name, t.SECTORS))]
    if not related:
        return 0, "Sin experiencia afín en tu perfil"
    if req.years is None:
        return 1, f"Experiencia afín: {related[0].name}"
    have = sum(i.years for i in related if i.years is not None)
    if have >= req.years:
        return 1, f"Piden {req.years:g} años y tienes {have:g}"
    if any(i.years is None for i in related):
        return None, "Indica los años de cada experiencia en tu perfil"
    return have / req.years, f"Piden {req.years:g} años y tienes {have:g}"


CHECKERS = {
    "education": ("education", _education),
    "experience": ("experience", _experience),
    "skills": ("skill", _skill),
    "languages": ("language", _language),
}


def _from_requirements(key: str, weight: int, offer: Offer, items: Sequence[ItemLike]) -> Criterion:
    kind, checker = CHECKERS[key]
    own = [i for i in items if i.kind == kind]
    checks = []
    for req in (r for r in offer.requirements if r.kind == kind):
        value, reason = checker(req, own)
        label = f"{req.name} {req.level}".strip()
        if req.kind == "experience" and req.years:
            label = f"{req.name}: {req.years:g} años"
        checks.append(Check(label, value, req.mandatory, req.blocking, reason))
    known = [(c.value, 1 if c.mandatory else DESIRABLE_WEIGHT) for c in checks if c.value is not None]
    if not known:
        return Criterion(key, weight, None, "La oferta no lo indica" if not checks else "Faltan datos", checks)
    return Criterion(key, weight, sum(v * w for v, w in known) / sum(w for _, w in known), "", checks)


def _location(offer: Offer, prefs: Prefs) -> tuple[float | None, str]:
    if offer.modality == "remoto":
        return 1, "Teletrabajo"
    if not offer.location:
        return None, "La oferta no indica ubicación"
    place = t.normalize(offer.location)
    if any(t.has_term(place, t.normalize(p)) for p in prefs.locations):
        return 1, f"{offer.location} está entre tus zonas prioritarias"
    if t.is_madrid_region(offer.location):
        return 0.6, f"{offer.location} está en la Comunidad de Madrid, fuera de tus zonas prioritarias"
    return 0, f"{offer.location} está fuera de tus zonas"


def _modality(offer: Offer, prefs: Prefs) -> tuple[float | None, str]:
    if offer.modality is None:
        return None, "La oferta no indica modalidad"
    label = t.MODALITIES[offer.modality]
    return (1, f"{label}, entre tus preferencias") if offer.modality in prefs.modalities else (
        0, f"{label}, fuera de tus preferencias")  # fmt: skip


def _salary(offer: Offer, prefs: Prefs) -> tuple[float | None, str]:
    if not prefs.salary_min:
        return None, "No has indicado salario mínimo"
    if not offer.salary_max:
        return None, "La oferta no publica salario"
    if offer.salary_max >= prefs.salary_min:
        return 1, "Alcanza tu mínimo"
    return offer.salary_max / prefs.salary_min, "Por debajo de tu mínimo"


def evaluate(offer: Offer, items: Sequence[ItemLike], prefs: Prefs) -> Result:
    weights = {**DEFAULT_WEIGHTS, **prefs.weights}
    criteria = [_from_requirements(k, weights[k], offer, items) for k in CHECKERS]
    for key, fn in (("location", _location), ("modality", _modality), ("salary", _salary)):
        value, reason = fn(offer, prefs)
        criteria.append(Criterion(key, weights[key], value, reason))

    known = [(c.value, c.weight) for c in criteria if c.value is not None and c.weight > 0]
    coverage = sum(w for _, w in known)
    warnings = []
    if offer.contract and offer.contract not in prefs.contracts:
        warnings.append(f"Contrato {t.CONTRACTS[offer.contract].lower()}, fuera de tus preferencias")
    if offer.workday and offer.workday not in prefs.workdays:
        warnings.append(f"{t.WORKDAYS[offer.workday]}, fuera de tus preferencias")
    if coverage < MIN_COVERAGE:
        return Result(None, coverage, "sin_datos", None, criteria, warnings)

    raw = sum(v * w for v, w in known) / coverage * 100
    checks = [c for criterion in criteria for c in criterion.checks if c.mandatory and c.value is not None]
    limit = 100
    if any(c.value < 0.5 for c in checks if c.value is not None):
        limit = CAP_MANDATORY
    if any(c.blocking and c.value < 1 for c in checks if c.value is not None):
        limit = CAP_BLOCKING
    score = min(int(raw + 0.5), limit)
    verdict = "recomendada" if score >= RECOMMENDED else "revisar" if score >= REVIEW else "baja"
    return Result(score, coverage, verdict, limit if score < int(raw + 0.5) else None, criteria, warnings)
