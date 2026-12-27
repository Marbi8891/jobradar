import pytest

from app.extract import Requirement as R
from app.models import ProfileItem
from app.scoring import DEFAULT_WEIGHTS, Offer, Prefs, evaluate


def item(kind, name, level="", years=None, completed=True):
    return ProfileItem(kind=kind, name=name, level=level, years=years, completed=completed)


ITEMS = [
    item("education", "Técnico en Gestión Administrativa", "FP Grado Medio"),
    item("education", "DAW", "FP Grado Superior", completed=False),
    item("experience", "Auxiliar administrativo", years=1.6),
    item("skill", "Microsoft Excel", "Avanzado"),
    item("skill", "SQL"),
    item("language", "Inglés", "B2"),
]
PREFS = Prefs(["Getafe"], ["hibrido", "remoto"], ["indefinido"], ["completa"], None, DEFAULT_WEIGHTS)


def offer(*reqs, **kw):
    base = dict(location="Getafe", modality="hibrido", contract="indefinido", workday="completa", salary_max=None)
    return Offer(**(base | kw), requirements=reqs)


FULL = (
    R("education", "FP Grado Medio"),
    R("experience", "Auxiliar administrativo", years=2),
    R("skill", "Excel"),
    R("skill", "SQL", mandatory=False),
    R("language", "Inglés", level="B1", mandatory=False),
)


def value(result, key):
    return next(c.value for c in result.criteria if c.key == key)


def test_worked_example():
    r = evaluate(offer(*FULL), ITEMS, PREFS)
    # (15 + 25·0,8 + 25 + 10 + 10 + 10) / 95
    assert (r.score, r.coverage, r.verdict, r.cap) == (95, 95, "recomendada", None)


def test_unmet_mandatory_caps_at_74():
    r = evaluate(offer(*FULL, R("skill", "A3")), ITEMS, PREFS)
    assert value(r, "skills") == pytest.approx(1.4 / 2.4)
    assert (r.score, r.cap, r.verdict) == (74, 74, "revisar")


def test_unmet_blocking_caps_at_49():
    r = evaluate(offer(*FULL, R("skill", "A3", blocking=True)), ITEMS, PREFS)
    assert (r.score, r.verdict) == (49, "baja")


def test_partial_blocking_also_caps():
    r = evaluate(offer(*FULL, R("language", "Inglés", level="C1", blocking=True)), ITEMS, PREFS)
    assert (r.score, r.verdict) == (49, "baja")


def test_unmet_desirable_never_caps():
    r = evaluate(offer(*FULL, R("skill", "SAP", mandatory=False)), ITEMS, PREFS)
    assert r.cap is None and r.score > 74


def test_missing_data_is_not_a_zero():
    r = evaluate(offer(), ITEMS, PREFS)
    assert (r.score, r.coverage, r.verdict) == (None, 20, "sin_datos")
    assert value(r, "skills") is None


def test_unknown_years_are_not_invented():
    r = evaluate(offer(R("experience", "Administración", years=2)), [item("experience", "Administración")], PREFS)
    check = next(c for c in r.criteria if c.key == "experience").checks[0]
    assert check.value is None and "Indica los años" in check.reason


def test_education_in_progress_counts_half():
    r = evaluate(offer(R("education", "FP Grado Superior")), ITEMS, PREFS)
    assert value(r, "education") == 0.5


def test_language_levels():
    def lang(level):
        return value(evaluate(offer(R("language", "Inglés", level=level)), ITEMS, PREFS), "languages")

    assert (lang("B1"), lang("B2"), lang("C1"), lang("C2")) == (1, 1, 0.5, 0)


def test_location_and_salary():
    assert value(evaluate(offer(location="Pinto"), ITEMS, PREFS), "location") == 0.6
    assert value(evaluate(offer(location="Sevilla"), ITEMS, PREFS), "location") == 0
    assert value(evaluate(offer(location="Sevilla", modality="remoto"), ITEMS, PREFS), "location") == 1
    prefs = Prefs(**{**PREFS.__dict__, "salary_min": 20_000})
    assert value(evaluate(offer(salary_max=15_000), ITEMS, prefs), "salary") == 0.75


def test_weights_change_the_result():
    weights = dict.fromkeys(DEFAULT_WEIGHTS, 0) | {"modality": 100}
    prefs = Prefs(**{**PREFS.__dict__, "weights": weights})
    assert evaluate(offer(modality="presencial"), ITEMS, prefs).score == 0


def test_contract_mismatch_warns():
    assert "temporal" in evaluate(offer(contract="temporal"), ITEMS, PREFS).warnings[0]


def test_empty_everything():
    r = evaluate(Offer("", None, None, None, None, []), [], PREFS)
    assert (r.score, r.verdict) == (None, "sin_datos")
