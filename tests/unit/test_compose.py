from types import SimpleNamespace

import pytest

from app.compose import build_cv
from app.schemas import ProfileData


def item(kind, name, level=""):
    return SimpleNamespace(kind=kind, name=name, level=level, years=None, completed=True, detail="")


ITEMS = [
    item("skill", "Microsoft Excel"),
    item("skill", "Trabajo en equipo"),
    item("skill", "Python"),
    item("skill", "Nmap"),
    item("education", "Ciberseguridad: Red Team"),
    item("education", "Desarrollo de Aplicaciones Web (DAW)", "FP Grado Superior"),
]


@pytest.mark.parametrize(
    ("title", "asked", "hidden"),
    [
        ("Auxiliar administrativo", [], ["Python", "Nmap", "Red Team"]),
        ("Auxiliar administrativo", ["Python"], ["Nmap", "Red Team"]),
        ("Técnico de soporte", [], []),
        ("Puesto sin sector", [], []),
    ],
)
def test_cv_leaves_out_unrequested_technical_items(title, asked, hidden):
    requirements = [SimpleNamespace(kind="skill", name=n) for n in asked]
    job = SimpleNamespace(title=title, company="", sector=None, requirements=requirements)
    cv = build_cv(ProfileData(), ITEMS, job, "")
    for name in ("Microsoft Excel", "Trabajo en equipo", "Python", "Nmap", "Red Team", "(DAW)"):
        assert (name in cv) is (name not in hidden)
