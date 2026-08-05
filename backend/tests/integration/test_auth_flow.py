"""Integration test for the real /auth/register and /auth/login routes,
through the actual RLS-restricted DB session (app/core/database.py's
`engine`, connected as `patentflow_app`, not the migration/superuser role).

This is the level lower-level unit tests (tests/unit/test_auth.py) can't
catch: register/login went through a period where they were completely
broken by RLS -- inserting the first user of a new firm violated the RLS
policy (no app.firm_id exists yet to satisfy it), and login's "find user by
email" SELECT returned zero rows regardless of correct credentials (RLS
hides everything without app.firm_id, and you can't know which firm's
context to set before you've found the user). Only a real end-to-end HTTP
call against the real role caught it -- a unit test mocking the DB, or one
using the superuser role, would not have.
"""

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from app.core.settings import settings
from app.main import app


def _db_available() -> bool:
    try:
        engine = create_engine(settings.database_url, pool_pre_ping=True)
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(
    not _db_available(),
    reason="Postgres not available — auth integration test requires a running database",
)

_TABLES_IN_DELETE_ORDER = (
    "user_feedback",
    "ai_drafts",
    "deadlines",
    "documents",
    "patent_files",
    "users",
    "firms",
)


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(autouse=True)
def _clean_db():
    admin_engine = create_engine(settings.migration_database_url, pool_pre_ping=True)
    with admin_engine.begin() as conn:
        for table in _TABLES_IN_DELETE_ORDER:
            conn.execute(text(f"DELETE FROM {table}"))
    yield
    with admin_engine.begin() as conn:
        for table in _TABLES_IN_DELETE_ORDER:
            conn.execute(text(f"DELETE FROM {table}"))


def _unique_email() -> str:
    return f"{uuid.uuid4().hex[:12]}@test.com"


def test_register_creates_firm_and_user(client):
    email = _unique_email()
    response = client.post(
        "/auth/register",
        json={"email": email, "password": "testpass123", "firm_name": "Auth Flow Firm"},
    )
    assert response.status_code == 200, response.text
    assert "access_token" in response.json()


def test_register_duplicate_email_rejected(client):
    email = _unique_email()
    body = {"email": email, "password": "testpass123", "firm_name": "Dup Firm"}
    first = client.post("/auth/register", json=body)
    assert first.status_code == 200, first.text

    second = client.post("/auth/register", json=body)
    assert second.status_code == 409


def test_register_second_user_joins_existing_firm(client):
    firm_name = "Shared Firm"
    first = client.post(
        "/auth/register",
        json={"email": _unique_email(), "password": "testpass123", "firm_name": firm_name},
    )
    assert first.status_code == 200, first.text

    second = client.post(
        "/auth/register",
        json={"email": _unique_email(), "password": "testpass123", "firm_name": firm_name},
    )
    assert second.status_code == 200, second.text


def test_login_success(client):
    email = _unique_email()
    client.post(
        "/auth/register",
        json={"email": email, "password": "testpass123", "firm_name": "Login Firm"},
    )
    response = client.post("/auth/login", json={"email": email, "password": "testpass123"})
    assert response.status_code == 200, response.text
    assert "access_token" in response.json()


def test_login_wrong_password_rejected(client):
    email = _unique_email()
    client.post(
        "/auth/register",
        json={"email": email, "password": "testpass123", "firm_name": "Login Firm 2"},
    )
    response = client.post("/auth/login", json={"email": email, "password": "wrong-password"})
    assert response.status_code == 401


def test_login_unknown_email_rejected(client):
    response = client.post(
        "/auth/login", json={"email": _unique_email(), "password": "whatever123"}
    )
    assert response.status_code == 401


def test_register_then_me_round_trip(client):
    email = _unique_email()
    register = client.post(
        "/auth/register",
        json={"email": email, "password": "testpass123", "firm_name": "Me Firm"},
    )
    token = register.json()["access_token"]

    me = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200, me.text
    body = me.json()
    assert body["email"] == email
    assert body["firm_name"] == "Me Firm"
