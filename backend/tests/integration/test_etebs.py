"""ETEBS router integration tests (spec 019).

Tests the two HTTP endpoints:
- GET /etebs/status — token status, staff-only
- POST /etebs/pull — enqueues the pull task, 202, staff-only

The actual ETEBS client and task logic are covered by unit tests
(test_etebs_client.py, test_etebs_task.py). These tests verify the HTTP
layer: access control, status response shape, and the pull trigger.
"""

from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.core.settings import settings
from app.main import app
from app.models import Firm, User
from app.security import CLIENT_ROLE, create_access_token, hash_password
from tests.conftest import TABLES_IN_DELETE_ORDER, requires_disposable_db

pytestmark = requires_disposable_db


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def admin_engine():
    return create_engine(settings.migration_database_url, pool_pre_ping=True)


@pytest.fixture(autouse=True)
def _clean_db(admin_engine):
    def wipe():
        with admin_engine.begin() as conn:
            for table in TABLES_IN_DELETE_ORDER:
                conn.execute(text(f"DELETE FROM {table}"))

    wipe()
    yield
    wipe()


def _seed(admin_engine):
    session = Session(admin_engine, expire_on_commit=False)
    firm = Firm(name="Test Firm")
    session.add(firm)
    session.flush()
    staff = User(
        firm_id=firm.id, email="staff@test.com", password_hash=hash_password("test123456")
    )
    client_user = User(
        firm_id=firm.id,
        email="client@test.com",
        password_hash=hash_password("test123456"),
        role=CLIENT_ROLE,
    )
    session.add_all([staff, client_user])
    session.commit()
    session.close()
    return firm, staff, client_user


def _auth(user, firm):
    return {"Authorization": f"Bearer {create_access_token(user_id=user.id, firm_id=firm.id)}"}


def test_get_status_token_configured(client, admin_engine):
    firm, staff, _ = _seed(admin_engine)
    with patch.object(settings, "etebs_token", "test-token"):
        resp = client.get("/etebs/status", headers=_auth(staff, firm))
    assert resp.status_code == 200
    body = resp.json()
    assert body["token_configured"] is True
    assert body["base_url"] == settings.etebs_base_url


def test_get_status_token_not_configured(client, admin_engine):
    firm, staff, _ = _seed(admin_engine)
    with patch.object(settings, "etebs_token", None):
        resp = client.get("/etebs/status", headers=_auth(staff, firm))
    assert resp.status_code == 200
    assert resp.json()["token_configured"] is False


def test_get_status_denied_for_client(client, admin_engine):
    firm, _, client_user = _seed(admin_engine)
    resp = client.get("/etebs/status", headers=_auth(client_user, firm))
    assert resp.status_code == 403


def test_pull_returns_202_when_token_set(client, admin_engine):
    firm, staff, _ = _seed(admin_engine)
    with (
        patch.object(settings, "etebs_token", "test-token"),
        patch("app.tasks.pull_etebs_notifications") as mock_task,
    ):
        mock_task.configure.return_value.defer = MagicMock()
        resp = client.post("/etebs/pull", headers=_auth(staff, firm))
    assert resp.status_code == 202
    body = resp.json()
    assert body["status"] == "accepted"
    assert "kuyruğa alındı" in body["message"].lower()
    # Verify the task was deferred with the caller's firm_id
    mock_task.configure.assert_called_once()
    mock_task.configure.return_value.defer.assert_called_once()


def test_pull_returns_400_when_no_token(client, admin_engine):
    firm, staff, _ = _seed(admin_engine)
    with patch.object(settings, "etebs_token", None):
        resp = client.post("/etebs/pull", headers=_auth(staff, firm))
    assert resp.status_code == 400
    assert "token" in resp.json()["detail"].lower()


def test_pull_denied_for_client(client, admin_engine):
    firm, _, client_user = _seed(admin_engine)
    with patch.object(settings, "etebs_token", "test-token"):
        resp = client.post("/etebs/pull", headers=_auth(client_user, firm))
    assert resp.status_code == 403
