"""La web y el servidor calculan lo mismo con código distinto (JavaScript y Python). Aquí se comparan."""

import json
import random
from dataclasses import asdict
from typing import Any

import pytest
from playwright.sync_api import Browser, Page

from app import extract as rules
from app import text as t
from app.extract import Requirement, extract
from app.models import ProfileItem
from app.nlsearch import parse_query
from app.scoring import DEFAULT_WEIGHTS, Offer, Prefs, evaluate

INTRO = [
    "",
    "Empresa de Getafe busca personal.",
    "Oferta en Alcalá de Henares, híbrido.",
    "Puesto 100% remoto en Barcelona.",
]
REQUIREMENTS = [
    "- Imprescindible Excel avanzado",
    "- Al menos 2 años de experiencia en puesto similar",
    "- ContaPlus",
    "- Inglés B1",
    "- Grado Medio o Grado Superior en Administración",
    "- Experiencia mínima de 6 meses",
    "- No se requiere experiencia",
    "- Inglés nivel alto y alemán básico",
    "- Carnet de conducir",
    "- Python, Docker y PostgreSQL",
    "- SAP y Microsoft Office",
    "- 1,5 años de experiencia en atención al cliente",
]
OFFERED = [
    "Contrato indefinido, jornada completa",
    "Contrato temporal, media jornada",
    "Salario: 19.000 - 21.000 € brutos/año",
    "1.400 € brutos mensuales en 14 pagas",
    "Entre 22k y 26k",
    "Sin teletrabajo",
    "Beca en prácticas",
    "Salario 1.500 €/mes",
]
TITLES = [
    "Auxiliar administrativo/a",
    "Desarrollador Python junior",
    "Técnico de soporte IT",
    "Contable",
    "Analista SOC",
    "Recepcionista",
]
QUERIES = [
    "Encuentra trabajos de auxiliar administrativo en Leganés",
    "Busca empleos de Python junior en Madrid",
    "Encuentra ofertas híbridas de administración",
    "Busca puestos de soporte técnico sin experiencia",
    "Busca empleos con salarios superiores a 25.000 euros brutos anuales",
    "administrativo en la Comunidad de Madrid",
    "remoto 30k C#",
    "",
]


def offers(n: int) -> list[tuple[str, str]]:
    rnd = random.Random(2026)  # siempre las mismas ofertas
    out = []
    for _ in range(n):
        required = rnd.sample(REQUIREMENTS, rnd.randint(0, 4))
        desirable = rnd.sample(REQUIREMENTS, rnd.randint(0, 2))
        offered = rnd.sample(OFFERED, rnd.randint(0, 3))
        body = [rnd.choice(INTRO), "Requisitos:", *required, "Se valorará:", *desirable, "Se ofrece:", *offered]
        out.append((rnd.choice(TITLES), "\n".join(body)))
    return out


def profile(rnd: random.Random) -> list[dict[str, Any]]:
    pool = [
        ("education", "Técnico en Gestión Administrativa", "FP Grado Medio", None, True),
        ("education", "DAW", "FP Grado Superior", None, False),
        ("experience", "Auxiliar administrativo", "", 1.6, True),
        ("experience", "Atención al cliente", "", None, True),
        ("experience", "Desarrollo Python", "", 0.5, True),
        ("skill", "Microsoft Excel", "Avanzado", None, True),
        ("skill", "Microsoft Office", "", None, True),
        ("skill", "Python", "", None, True),
        ("language", "Inglés", "B2", None, True),
        ("language", "Alemán", "", None, True),
    ]
    chosen = rnd.sample(pool, rnd.randint(1, len(pool)))
    return [dict(zip(("kind", "name", "level", "years", "completed"), row, strict=True)) for row in chosen]


@pytest.fixture(scope="module")
def js(browser: Browser, url: str) -> Any:
    page: Page = browser.new_page()
    page.goto(url)
    page.evaluate("async () => { window.core = await import('./js/core.js') }")
    yield page
    page.close()


def test_vocabulary_is_in_sync(js: Page) -> None:
    v = js.evaluate("() => VOCAB")
    plain = lambda x: json.loads(json.dumps(x))  # noqa: E731
    for name in ("SECTORS", "SKILLS", "LANGUAGES", "DEGREES", "MADRID"):
        assert v[name] == plain(getattr(t, name)), name
    assert v["OTHER"] == plain(t.OTHER_CITIES)
    assert v["IMPLIED"] == plain(t.IMPLIED_BY)
    assert sorted(v["OFFICE"]) == sorted(t.OFFICE)
    assert v["LEVELS_EDU"] == plain(t.EDUCATION_LEVELS)
    assert sorted(map(sorted, v["FAMILIES"])) == sorted(map(sorted, t.FAMILIES))
    for name in ("DESIRABLE", "BLOCKING", "REQUIRED", "DUTIES", "OFFER"):
        assert v[name] == plain(getattr(rules, name)), name
    assert js.evaluate("() => core.WEIGHTS") == DEFAULT_WEIGHTS


def test_extraction_matches(js: Page) -> None:
    cases = offers(300)
    got = js.evaluate("(cases) => cases.map(([title, text]) => core.extract(title, text))", cases)
    for (title, body), web in zip(cases, got, strict=True):
        server = asdict(extract(title, body))
        requirements = [
            {k: r.get(k) or None for k in ("kind", "name", "level", "years")}
            | {k: r[k] for k in ("mandatory", "blocking")}
            for r in web.pop("requirements")
        ]
        expected = [
            {k: r[k] or None for k in ("kind", "name", "level", "years")} | {k: r[k] for k in ("mandatory", "blocking")}
            for r in server.pop("requirements")
        ]
        assert web == server, body
        assert requirements == expected, body


def test_score_matches(js: Page) -> None:
    rnd = random.Random(7)
    cases = []
    for title, body in offers(300):
        found = extract(title, body)
        prefs = {
            "locations": rnd.choice([["Getafe"], ["Leganés", "Madrid"]]),
            "modalities": rnd.choice([["hibrido", "remoto"], ["presencial"]]),
            "contracts": ["indefinido"],
            "workdays": ["completa"],
            "salary_min": rnd.choice([None, 18_000, 24_000]),
            "weights": DEFAULT_WEIGHTS,
        }
        cases.append((asdict(found), profile(rnd), prefs))
    got = js.evaluate("(cases) => cases.map(([offer, items, prefs]) => core.evaluate(offer, items, prefs))", cases)
    seen = set()
    for (found, items, prefs), web in zip(cases, got, strict=True):
        offer = Offer(
            **{k: found[k] for k in ("location", "modality", "contract", "workday", "salary_max")},
            requirements=[Requirement(**r) for r in found["requirements"]],
        )
        server = evaluate(offer, [ProfileItem(**i) for i in items], Prefs(**prefs))
        keys = ("score", "coverage", "verdict", "cap")
        assert {k: web[k] for k in keys} == {k: getattr(server, k) for k in keys}, (found, items)
        assert {c["key"]: c["value"] for c in web["criteria"]} == {
            c.key: pytest.approx(c.value) if c.value is not None else None for c in server.criteria
        }
        seen.add(server.verdict)
    assert seen == {"recomendada", "revisar", "baja", "sin_datos"}, "los casos deben cubrir todos los resultados"


@pytest.mark.parametrize("query", QUERIES)
def test_search_matches(js: Page, query: str) -> None:
    assert js.evaluate("(q) => core.parseQuery(q)", query) == parse_query(query).model_dump()
