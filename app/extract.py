"""Extracción por reglas del texto de una oferta. No usa IA ni red; el usuario revisa el resultado."""

import re
from dataclasses import asdict, dataclass, field
from typing import Any

from app import text as t

DESIRABLE = ("valorable", "se valora", "se valorara", "valoraremos", "deseable", "deseables", "se aprecia",
             "nice to have", "no imprescindible", "sera un plus", "es un plus")  # fmt: skip
BLOCKING = ("imprescindible", "imprescindibles", "excluyente", "indispensable", "requisito obligatorio")
REQUIRED = ("requisitos", "requisitos minimos", "que buscamos", "se requiere", "perfil", "necesitas")
DUTIES = ("funciones", "tareas", "responsabilidades", "que haras", "tu dia a dia")
OFFER = ("se ofrece", "ofrecemos", "que ofrecemos", "beneficios", "condiciones")
NUMBERS = {"un": 1, "una": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5}
QTY = r"(\d+(?:[.,]\d+)?|un|una|dos|tres|cuatro|cinco)"
YEARS_BEFORE = re.compile(
    rf"{QTY}(?:\s*(?:-|a|o)\s*\d+)?\s*(anos?|meses|mes)\s*(?:minim[oa]s?\s*)?(?:de\s*)?experiencia"
)
YEARS_AFTER = re.compile(
    r"experiencia[^.;\n]{0,60}?(?:de|minima|al menos|minimo|:)\s*(?:de\s*)?"
    rf"{QTY}(?:\s*(?:-|a|o)\s*\d+)?\s*(anos?|meses|mes)\b"
)
NO_EXPERIENCE = re.compile(
    r"sin experiencia|no (?:es necesaria|se requiere|hace falta|necesaria) (?:la )?experiencia"
    r"|experiencia (?:no requerida|no necesaria|previa no)"
)
MONEY = re.compile(r"(\d{1,3}(?:[.\s]\d{3})+|\d+(?:[.,]\d+)?\s*k\b|\d{3,6})(?:,\d{2})?\s*(€|euros?|eur\b)?")
LEVEL = re.compile(r"\b([abc][12])\b|\b(nativ[oa]|bilingue)\b")
LEVEL_WORDS = {
    "avanzado": "C1",
    "fluido": "C1",
    "alto": "C1",
    "medio-alto": "B2",
    "medio": "B1",
    "basico": "A2",
}


@dataclass
class Requirement:
    kind: str
    name: str
    level: str = ""
    years: float | None = None
    mandatory: bool = True
    blocking: bool = False


@dataclass
class Extraction:
    location: str = ""
    modality: str | None = None
    contract: str | None = None
    workday: str | None = None
    sector: str | None = None
    salary_min: int | None = None
    salary_max: int | None = None
    requirements: list[Requirement] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _any(n: str, terms: tuple[str, ...]) -> bool:
    return any(t.has_term(n, term) for term in terms)


def parse_modality(n: str) -> str | None:
    if _any(n, ("hibrido", "hibrida", "hibridas", "hibridos", "semipresencial")):
        return "hibrido"
    if _any(n, ("sin teletrabajo", "no teletrabajo")):
        return "presencial"
    if _any(n, ("teletrabajo", "remoto", "remota", "en remoto", "100% remoto", "remote")):
        return "remoto"
    return "presencial" if _any(n, ("presencial", "presenciales")) else None


def parse_contract(n: str) -> str | None:
    if _any(n, ("practicas", "beca", "becario", "becaria")):
        return "practicas"
    if _any(n, ("indefinido", "indefinida", "indefinidos", "contrato fijo")):
        return "indefinido"
    return "temporal" if _any(n, ("temporal", "temporales", "sustitucion", "duracion determinada")) else None


def parse_workday(n: str) -> str | None:
    if _any(n, ("media jornada", "jornada parcial", "tiempo parcial", "part time", "a tiempo parcial")):
        return "parcial"
    return "completa" if _any(n, ("jornada completa", "tiempo completo", "full time")) else None


def parse_salary(n: str) -> tuple[int | None, int | None]:
    """Salario bruto anual. Un importe mensual se multiplica por 12 o por las pagas indicadas."""
    for line in re.split(r"[\n;]|\.\s", n):
        if not re.search(r"€|euros?|eur\b|\d\s*k\b", line):
            continue
        amounts: list[int] = []
        for raw, _ in MONEY.findall(line):
            is_k = raw.endswith("k")
            digits = raw.rstrip("k ").replace(" ", "")
            amounts.append(int(float(digits.replace(",", ".")) * 1000) if is_k else int(re.sub(r"[.,]", "", digits)))
        monthly = re.search(r"mes\b|mensual|/mes", line) is not None
        low, high = (700, 9000) if monthly else (10_000, 200_000)
        valid = [a for a in amounts if low <= a <= high][:2]
        if valid:
            pays = re.search(r"\b(12|14|15) pagas", line)
            factor = (int(pays.group(1)) if pays else 12) if monthly else 1
            return min(valid) * factor, max(valid) * factor
    return None, None


def parse_years(n: str) -> float | None:
    if NO_EXPERIENCE.search(n):
        return 0
    match = YEARS_BEFORE.search(n) or YEARS_AFTER.search(n)
    if not match:
        return None
    raw, unit = match.group(1), match.group(2)
    value = float(NUMBERS.get(raw) or raw.replace(",", "."))
    return round(value / 12, 1) if unit.startswith("mes") else value


def _language_level(n: str, terms: tuple[str, ...]) -> str:
    """Nivel escrito cerca del idioma, para no asignar a uno el nivel de otro."""
    for term in terms:
        at = re.search(rf"\b{term}\b", n)
        if not at:
            continue
        after = n[at.end() : at.end() + 25]
        before = n[max(0, at.start() - 22) : at.start()]
        for window in (re.split(r"[,;/]| y ", after)[0], re.split(r"[,;/]| y ", before)[-1]):
            if found := LEVEL.search(window):
                return "Nativo" if found.group(2) else found.group(1).upper()
            for word, level in LEVEL_WORDS.items():
                if t.has_term(window, word):
                    return level
    return ""


def _is_heading(n: str) -> bool:
    return len(n.split()) <= 5


def extract(title: str, description: str) -> Extraction:
    full = t.normalize(f"{title}\n{description}")
    lines = [ln.strip(" -•*·\t") for ln in re.split(r"\n|;|(?<=[a-záéíóú)])\.\s", description) if ln.strip()]
    normalized = "\n".join(t.normalize(ln) for ln in [title, *lines])

    places = t.find_locations(title) or t.find_locations(description)
    sectors = t.find_all(title, t.SECTORS) or t.find_all(description, t.SECTORS)
    result = Extraction(
        location=places[0] if places else "",
        modality=parse_modality(full),
        contract=parse_contract(full),
        workday=parse_workday(full),
        sector=sectors[0] if sectors else None,
    )
    result.salary_min, result.salary_max = parse_salary(normalized)

    found: dict[tuple[str, str], Requirement] = {}

    def add(req: Requirement) -> None:
        old = found.get((req.kind, req.name))
        if old is None:
            found[(req.kind, req.name)] = req
            return
        old.mandatory |= req.mandatory
        old.blocking |= req.blocking
        old.level = old.level or req.level
        old.years = old.years if old.years is not None else req.years

    mode, mode_blocking = "required", False
    for line in [title, *lines]:
        n = t.normalize(line)
        # «Requisitos: Excel» cambia de sección y además contiene un requisito.
        head = n.split(":")[0]
        if ":" in n or _is_heading(n):
            if _any(head, DESIRABLE):
                mode, mode_blocking = "desirable", False
            elif _any(head, OFFER):
                mode, mode_blocking = "offer", False
            elif _any(head, DUTIES):
                mode, mode_blocking = "duties", False
            elif _any(head, REQUIRED) or (line.endswith(":") and _any(head, BLOCKING)):
                mode, mode_blocking = "required", _any(head, BLOCKING)
        if mode == "offer":
            continue
        desirable = _any(n, DESIRABLE)
        blocking = not desirable and (_any(n, BLOCKING) or (mode_blocking and mode == "required"))
        mandatory = blocking or (not desirable and mode == "required")

        for skill in t.find_all(line, t.SKILLS):
            add(Requirement("skill", skill, mandatory=mandatory, blocking=blocking))
        for language in t.find_all(line, t.LANGUAGES):
            add(
                Requirement(
                    "language",
                    language,
                    level=_language_level(n, t.LANGUAGES[language]),
                    mandatory=mandatory,
                    blocking=blocking,
                )
            )
        for degree in t.find_all(line, t.DEGREES):
            add(Requirement("education", degree, mandatory=mandatory, blocking=blocking))
        for level, (_, terms) in t.EDUCATION_LEVELS.items():
            if _any(n, terms):
                add(Requirement("education", level, mandatory=mandatory, blocking=blocking))
        years = parse_years(n)
        if years is not None:
            area = t.find_all(line, t.SECTORS) or sectors
            add(
                Requirement(
                    "experience",
                    area[0] if area else "General",
                    years=years,
                    mandatory=mandatory,
                    blocking=blocking,
                )
            )

    reqs = list(found.values())
    # «Grado Medio o Superior»: basta con el nivel más bajo; el resto pasa a deseable.
    levels = [r for r in reqs if r.name in t.EDUCATION_LEVELS and r.mandatory]
    if levels:
        lowest = min(t.EDUCATION_LEVELS[r.name][0] for r in levels)
        for r in levels:
            if t.EDUCATION_LEVELS[r.name][0] > lowest:
                r.mandatory = r.blocking = False
    result.requirements = reqs
    return result
