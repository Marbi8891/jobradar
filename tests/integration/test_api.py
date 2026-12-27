from datetime import date, timedelta

import pytest
from conftest import ACCOUNT
from sqlalchemy import event, text

from app.db import get_engine

EXCEL = {"kind": "skill", "name": "Excel"}


# --- Cuenta y seguridad ---


def test_registration_closes_after_first_account(client):
    other = {"email": "otra@example.com", "password": "otra-clave-larga"}
    assert client.post("/api/auth/setup", json=other).status_code == 403


def test_private_routes_need_session(anon):
    for path in (
        "profile",
        "preferences",
        "accessibility",
        "jobs",
        "jobs/board",
        "dashboard",
        "account/export",
    ):
        assert anon.get(f"/api/{path}").status_code == 401, path


def test_csrf_is_required(client):
    del client.headers["x-csrf-token"]
    assert client.post("/api/jobs", json={"title": "Puesto"}).status_code == 403


def test_login_logout_and_rate_limit(client):
    assert client.post("/api/auth/logout").status_code == 204
    assert client.get("/api/profile").status_code == 401
    bad = {**ACCOUNT, "password": "clave-equivocada"}
    assert [client.post("/api/auth/login", json=bad).status_code for _ in range(6)] == [401] * 5 + [429]
    assert client.post("/api/auth/login", json=ACCOUNT).status_code == 429


def test_password_change_revokes_old_session(client):
    old = client.cookies["jobradar_session"]
    body = {"current": ACCOUNT["password"], "new": "clave-nueva-y-larga"}
    assert client.post("/api/auth/password", json=body).status_code == 200
    client.cookies.clear()
    client.cookies.set("jobradar_session", old)
    assert client.get("/api/profile").status_code == 401


def test_secrets_never_stored_or_echoed(client, anon):
    with get_engine().connect() as c:
        stored = c.execute(text("SELECT password_hash FROM users")).scalar_one()
        token = c.execute(text("SELECT token_hash FROM sessions")).scalar_one()
    assert stored.startswith("$argon2id$") and token != client.cookies["jobradar_session"]
    r = anon.post("/api/auth/login", json={"email": "no-es-correo", "password": "secreto-que-no-sale"})
    assert r.status_code == 422 and "secreto-que-no-sale" not in r.text


def test_security_headers(anon):
    r = anon.get("/")
    assert r.status_code == 200 and "script-src 'self'" in r.headers["content-security-policy"]
    assert "unsafe-inline" not in r.headers["content-security-policy"]
    assert anon.get("/", headers={"host": "malo.example"}).status_code == 400


def test_body_limit(client):
    assert client.post("/api/jobs", json={"title": "x" * 1_100_000}).status_code == 413


def test_url_scheme_is_validated(add):
    add(url="javascript:alert(1)", status=422)


def test_hostile_text_is_data(client, add):
    title = "'; DROP TABLE jobs; -- <script>alert(1)</script>"
    assert add(title=title)["title"] == title
    assert client.get("/api/jobs", params={"q": "'; DROP TABLE jobs; --"}).status_code == 200
    assert client.get("/api/jobs").json()["total"] == 1


# --- Datos privados ---


def test_accessibility_is_encrypted_and_isolated(client, add):
    secret = "Mesa regulable en altura"
    assert client.put("/api/accessibility", json={"text": secret}).status_code == 204
    assert client.get("/api/accessibility").json()["text"] == secret
    with get_engine().connect() as c:
        raw = bytes(c.execute(text("SELECT ciphertext FROM accessibility_needs")).scalar_one())
    assert secret.encode() not in raw
    assert secret not in str(add())
    client.put("/api/accessibility", json={"text": ""})
    with get_engine().connect() as c:
        assert c.execute(text("SELECT count(*) FROM accessibility_needs")).scalar_one() == 0


def test_export_and_delete(client, add):
    job = add()
    client.post(f"/api/jobs/{job['id']}/notes", json={"text": "Llamar el lunes"})
    export = client.get("/api/account/export").json()
    assert export["jobs"][0]["events"][0]["text"] == "Llamar el lunes"
    assert client.post("/api/account/delete", json={"password": "no"}).status_code == 400
    assert client.post("/api/account/delete", json={"password": ACCOUNT["password"]}).status_code == 204
    with get_engine().connect() as c:
        for table in ("users", "sessions", "profiles", "profile_items", "preferences", "jobs", "job_events"):
            assert c.execute(text(f"SELECT count(*) FROM {table}")).scalar_one() == 0, table  # noqa: S608


# --- Ofertas ---


def test_new_account_starts_with_empty_profile(anon):
    r = anon.post("/api/auth/setup", json=ACCOUNT)
    assert r.status_code == 201 and anon.get("/api/profile").json()["items"] == []


def test_create_scores_and_explains(add):
    job = add(location="Getafe", modality="hibrido", requirements=[EXCEL])
    assert job["score"] is None and job["stage"] == "pendiente", "45 % de cobertura: faltan datos"
    more = [EXCEL, {"kind": "language", "name": "Inglés", "level": "B1"}]
    job = add(title="Administrativo", location="Getafe", modality="hibrido", requirements=more)
    assert job["stage"] == "recomendada"
    skills = next(c for c in job["score_detail"]["criteria"] if c["key"] == "skills")
    assert skills["checks"][0]["reason"] == "Lo tienes: Microsoft Excel"


def test_profile_change_rescores_but_respects_manual_stage(client, add):
    reqs = [EXCEL, {"kind": "language", "name": "Inglés", "level": "B2"}]
    auto = add(title="Uno", location="Getafe", modality="hibrido", requirements=reqs)
    moved = add(title="Otro distinto", location="Getafe", modality="hibrido", requirements=reqs)
    client.post(f"/api/jobs/{moved['id']}/stage", json={"stage": "preparando"})
    profile = client.get("/api/profile").json()
    profile["items"] = [i for i in profile["items"] if "Excel" not in i["name"]]
    assert client.put("/api/profile", json=profile).json() == {"rescored": 2}
    after = client.get(f"/api/jobs/{auto['id']}").json()
    assert after["score"] < auto["score"] and after["stage"] == "nueva"
    assert client.get(f"/api/jobs/{moved['id']}").json()["stage"] == "preparando"


def test_weights_must_sum_100(client):
    prefs = client.get("/api/preferences").json()
    prefs["weights"]["salary"] = 50
    r = client.put("/api/preferences", json=prefs)
    assert r.status_code == 422 and "sumar 100" in r.text


def test_duplicates(add):
    add(company="Acme", location="Getafe", url="https://www.example.com/oferta/1?utm_source=x", force=False)
    same = add(title="Otro título", url="https://example.com/oferta/1/", force=True, status=409)
    assert same["detail"]["can_force"] is False
    similar = dict(title="Auxiliar administrativo/a", company="ACME", location="Getafe")
    assert add(**similar, force=False, status=409)["detail"]["can_force"] is True
    add(**similar, force=True)
    add(title="Técnico de redes", company="Otra", location="Pinto", force=False)


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("Encuentra trabajos de auxiliar administrativo en Leganés", {"admin"}),
        ("Busca empleos de Python junior en Madrid", {"python"}),
        ("Encuentra ofertas híbridas de administración", {"admin"}),
        ("Busca puestos de soporte técnico sin experiencia", {"soporte"}),
        ("Busca empleos con salarios superiores a 25.000 euros brutos anuales", {"python", "senior"}),
        ("ofertas en la Comunidad de Madrid", {"admin", "python", "senior", "soporte"}),
    ],
)
def test_natural_language_search(client, add, query, expected):
    def years(n):
        return [{"kind": "experience", "name": "Informática", "years": n}]

    ids = {
        add("Auxiliar administrativo", location="Leganés", modality="hibrido", sector="Administración",
            salary_max=20_000)["id"]: "admin",
        add("Desarrollador Python", location="Madrid", salary_max=26_000, requirements=years(1))["id"]: "python",
        add("Python Developer", location="Madrid", salary_max=45_000, requirements=years(5))["id"]: "senior",
        add("Soporte técnico", location="Getafe", requirements=years(0))["id"]: "soporte",
        add("Soporte técnico avanzado", location="Sevilla", requirements=years(3))["id"]: "sevilla",
    }  # fmt: skip
    found = {ids[j["id"]] for j in client.get("/api/jobs", params={"q": query}).json()["items"]}
    assert found == expected


def test_stage_history_and_dashboard(client, add):
    sent = add("Enviada", sector="Administración", closes_at=str(date.today() + timedelta(days=2)))
    old = str(date.today() - timedelta(days=20))
    client.post(f"/api/jobs/{sent['id']}/stage", json={"stage": "enviada", "applied_at": old})
    quiet = client.get("/api/dashboard").json()
    assert [j["id"] for j in quiet["waiting"]] == [sent["id"]] and quiet["answered"] == 0
    detail = client.post(f"/api/jobs/{sent['id']}/stage", json={"stage": "entrevista"}).json()
    assert [e["to_stage"] for e in detail["events"]][:2] == ["entrevista", "enviada"]
    add("Con cierre", closes_at=str(date.today() + timedelta(days=2)))
    d = client.get("/api/dashboard").json()
    assert (d["total"], d["sent"], d["answered"], len(d["closing"]), d["waiting"]) == (2, 1, 1, 1, [])
    assert sum(w["count"] for w in d["sent_per_week"]) == 1


def test_update_and_delete(client, add):
    job = add(requirements=[EXCEL])
    body = {"title": "Nuevo título", "requirements": []}
    assert client.put(f"/api/jobs/{job['id']}", json=body).json()["requirements"] == []
    assert client.delete(f"/api/jobs/{job['id']}").status_code == 204
    assert client.get(f"/api/jobs/{job['id']}").status_code == 404


def test_listing_has_no_n_plus_one(client, add):
    def count():
        seen = []
        listener = lambda *a: seen.append(a[2])  # noqa: E731
        event.listen(get_engine(), "before_cursor_execute", listener)
        client.get("/api/jobs")
        client.get("/api/account/export")
        event.remove(get_engine(), "before_cursor_execute", listener)
        return len(seen)

    add("Uno", requirements=[EXCEL])
    few = count()
    for i in range(8):
        add(f"Puesto {i}", requirements=[EXCEL])
    assert count() == few
