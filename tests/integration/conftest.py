"""Necesita PostgreSQL. Usa la base de JOBRADAR_TEST_DATABASE_URL y la vacía en cada prueba."""

import os

import pytest

TEST_URL = os.environ.get("JOBRADAR_TEST_DATABASE_URL")
if not TEST_URL:
    pytest.skip("Falta JOBRADAR_TEST_DATABASE_URL", allow_module_level=True)
os.environ["JOBRADAR_DATABASE_URL"] = TEST_URL
os.environ["JOBRADAR_ALLOWED_HOSTS"] = "testserver"
os.environ.setdefault("JOBRADAR_ENCRYPTION_KEY", "A" * 43 + "=")

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sample import LOCATIONS, PROFILE  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.auth import limiter  # noqa: E402
from app.db import get_engine  # noqa: E402
from app.main import app  # noqa: E402

ACCOUNT = {"email": "ana@example.com", "password": "una-clave-larga-1"}


@pytest.fixture(scope="session", autouse=True)
def schema():
    command.upgrade(Config("alembic.ini"), "head")


@pytest.fixture
def anon():
    with get_engine().begin() as c:
        c.execute(text("TRUNCATE users, audit_log RESTART IDENTITY CASCADE"))
    limiter._failures.clear()
    with TestClient(app) as client:
        yield client


@pytest.fixture
def client(anon):
    r = anon.post("/api/auth/setup", json=ACCOUNT)
    assert r.status_code == 201
    anon.headers["x-csrf-token"] = r.json()["csrf_token"]
    assert anon.put("/api/profile", json=PROFILE).status_code == 200
    preferences = anon.get("/api/preferences").json() | {"locations": LOCATIONS}
    assert anon.put("/api/preferences", json=preferences).status_code == 200
    return anon


@pytest.fixture
def add(client):
    def _add(title="Auxiliar administrativo", status=201, force=True, **kw):
        r = client.post(f"/api/jobs?force={str(force).lower()}", json={"title": title, **kw})
        assert r.status_code == status, r.text
        return r.json()

    return _add
