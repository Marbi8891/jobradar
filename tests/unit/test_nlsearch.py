"""Los seis ejemplos del encargo, como pruebas de aceptación."""

import pytest

from app.nlsearch import Filters, parse_query


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("Encuentra trabajos de auxiliar administrativo en Leganés",
         Filters(text="auxiliar administrativo", location="Leganés")),
        ("Busca empleos de Python junior en Madrid", Filters(text="Python", location="Madrid", junior=True)),
        ("Encuentra ofertas híbridas de administración", Filters(text="administración", modality="hibrido")),
        ("Busca puestos de soporte técnico sin experiencia", Filters(text="soporte técnico", no_experience=True)),
        ("Encuentra ofertas de ciberseguridad junior", Filters(text="ciberseguridad", junior=True)),
        ("Busca empleos con salarios superiores a 25.000 euros brutos anuales", Filters(salary_min=25_000)),
        ("", Filters()),
        ("administrativo en la Comunidad de Madrid", Filters(text="administrativo", region=True)),
    ],
)  # fmt: skip
def test_examples(query, expected):
    assert parse_query(query) == expected
