import pytest

from app.extract import extract, parse_salary, parse_years
from app.text import find_all, find_locations, normalize

OFFER = """Empresa de servicios en Getafe selecciona auxiliar administrativo.

Funciones:
- Gestión administrativa y archivo de documentación
- Uso de CRM

Requisitos:
- Grado Medio o Grado Superior en Administración
- Imprescindible Excel avanzado
- Al menos 2 años de experiencia en puesto similar
- ContaPlus

Se valorará:
- Inglés B1
- SAP

Se ofrece:
- Contrato indefinido, jornada completa, modelo híbrido
- Salario: 19.000 - 21.000 € brutos/año
- Formación en Python
"""


def test_full_offer():
    r = extract("Auxiliar administrativo/a", OFFER)
    assert (r.location, r.modality, r.contract, r.workday) == ("Getafe", "hibrido", "indefinido", "completa")
    assert (r.salary_min, r.salary_max) == (19_000, 21_000)
    assert r.sector == "Auxiliar administrativo"
    reqs = {q.name: q for q in r.requirements}
    assert reqs["Excel"].blocking and reqs["Excel"].mandatory
    assert reqs["ContaPlus"].mandatory and not reqs["ContaPlus"].blocking
    assert not reqs["SAP"].mandatory and not reqs["CRM"].mandatory
    assert reqs["Inglés"].level == "B1" and not reqs["Inglés"].mandatory
    assert reqs["FP Grado Medio"].mandatory and not reqs["FP Grado Superior"].mandatory
    assert reqs["Auxiliar administrativo"].years == 2
    assert "Python" not in reqs, "lo que la empresa ofrece no es un requisito"
    assert "Técnico en Gestión Administrativa" not in reqs, "una tarea no es una titulación"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("salario 25.000 euros", (25_000, 25_000)),
        ("entre 22k y 26k", (22_000, 26_000)),
        ("1.500 €/mes", (18_000, 18_000)),
        ("1.400 € brutos mensuales en 14 pagas", (19_600, 19_600)),
        ("equipo de 25.000 personas", (None, None)),
        ("a convenir", (None, None)),
    ],
)
def test_salary(text, expected):
    assert parse_salary(normalize(text)) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Experiencia mínima de 3 años", 3),
        ("2-3 años de experiencia", 2),
        ("al menos un año de experiencia", 1),
        ("6 meses de experiencia", 0.5),
        ("no se requiere experiencia", 0),
        ("empresa con 20 años en el sector", None),
    ],
)
def test_years(text, expected):
    assert parse_years(normalize(text)) == expected


def test_languages_keep_their_own_level():
    r = extract("", "Inglés B2 y alemán A1")
    assert {q.name: q.level for q in r.requirements} == {"Inglés": "B2", "Alemán": "A1"}


def test_whole_words_and_longest_place():
    from app.text import SKILLS

    assert find_all("JavaScript", SKILLS) == ["JavaScript"]
    assert find_locations("San Sebastián de los Reyes") == ["San Sebastián de los Reyes"]


def test_empty_offer():
    assert extract("", "").requirements == []


def test_every_skill_recognises_its_own_name():
    from app.text import SKILLS

    assert [k for k in SKILLS if k not in find_all(k, SKILLS)] == []
