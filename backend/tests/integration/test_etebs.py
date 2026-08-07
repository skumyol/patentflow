"""ETEBS router integration tests (spec 019 + spec 025).

Tests the HTTP endpoints:
- POST /etebs/token — set per-firm token (spec 025)
- GET /etebs/status — connected/expiry status + last pull summary (spec 025)
- POST /etebs/pull — enqueues the pull task, 202, staff-only (spec 019)
- GET /etebs/inbox — tebliğ triage table, RLS-scoped (spec 025)

The actual ETEBS client and task logic are covered by unit tests
(test_etebs_client.py, test_etebs_task.py). These tests verify the HTTP
layer: access control, status response shape, token persistence, and
inbox RLS isolation.
"""

import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.core.settings import settings
from app.main import app
from app.models import AuditEvent, Document, Firm, PatentFile, User
from app.security import CLIENT_ROLE, create_access_token, hash_password
from tests.conftest import wipe_all, requires_disposable_db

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
    wipe_all(admin_engine)
    yield
    wipe_all(admin_engine)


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


def _seed_with_tebligat(admin_engine, firm_name, evrak_no, dosya_no, applicant=None):
    """Seed a firm with a tebliğ document for inbox testing."""
    session = Session(admin_engine, expire_on_commit=False)
    firm = Firm(name=firm_name)
    session.add(firm)
    session.flush()
    staff = User(
        firm_id=firm.id,
        email=f"staff@{firm_name.lower().replace(' ', '')}.com",
        password_hash=hash_password("test123456"),
    )
    session.add(staff)

    file = PatentFile(
        firm_id=firm.id,
        application_no=dosya_no,
        applicant=applicant,
    )
    session.add(file)
    session.flush()

    doc = Document(
        id=uuid.uuid4(),
        firm_id=firm.id,
        file_id=file.id,
        document_type="tebligat",
        original_filename=f"{evrak_no}.pdf",
        storage_key="test/key.pdf",
        processed_status="pending",
        extracted_data={
            "evrak_no": evrak_no,
            "dosya_no": dosya_no,
            "dosya_turu": "MARKA",
            "belge_aciklamasi": "Noksan evrak tebliği",
            "teblig_tarihi": "2026-08-07",
            "source": "etebs",
        },
    )
    session.add(doc)
    session.commit()
    session.close()
    return firm, staff


def _auth(user, firm):
    return {"Authorization": f"Bearer {create_access_token(user_id=user.id, firm_id=firm.id)}"}


# --- POST /etebs/token (spec 025) ---


def test_set_token_persists_and_returns_ack(client, admin_engine):
    firm, staff, _ = _seed(admin_engine)
    resp = client.post(
        "/etebs/token",
        json={"token": "test-token-12345"},
        headers=_auth(staff, firm),
    )
    assert resp.status_code == 200
    body = resp.json()
    assert "set_at" in body
    assert "expires_at" in body
    # Token value is never returned.
    assert "token" not in body

    # Verify the token was persisted in the DB.
    session = Session(admin_engine)
    db_firm = session.get_one(Firm, firm.id)
    assert db_firm.etebs_token == "test-token-12345"
    assert db_firm.etebs_token_set_at is not None
    session.close()


def test_set_token_denied_for_client(client, admin_engine):
    firm, _, client_user = _seed(admin_engine)
    resp = client.post(
        "/etebs/token",
        json={"token": "test-token"},
        headers=_auth(client_user, firm),
    )
    assert resp.status_code == 403


# --- GET /etebs/status (spec 025) ---


def test_status_not_connected_when_no_token(client, admin_engine):
    firm, staff, _ = _seed(admin_engine)
    with patch.object(settings, "etebs_token", None):
        resp = client.get("/etebs/status", headers=_auth(staff, firm))
    assert resp.status_code == 200
    body = resp.json()
    assert body["connected"] is False
    assert body["token_set_at"] is None
    assert body["expires_at"] is None


def test_status_connected_after_token_set(client, admin_engine):
    firm, staff, _ = _seed(admin_engine)
    # Set the token via the API.
    client.post(
        "/etebs/token",
        json={"token": "fresh-token"},
        headers=_auth(staff, firm),
    )
    resp = client.get("/etebs/status", headers=_auth(staff, firm))
    assert resp.status_code == 200
    body = resp.json()
    assert body["connected"] is True
    assert body["token_set_at"] is not None
    assert body["expires_at"] is not None


def test_status_expired_when_token_past_24h(client, admin_engine):
    firm, staff, _ = _seed(admin_engine)
    # Manually set an expired token in the DB.
    session = Session(admin_engine)
    db_firm = session.get_one(Firm, firm.id)
    db_firm.etebs_token = "old-token"
    db_firm.etebs_token_set_at = datetime.now(UTC) - timedelta(hours=25)
    session.commit()
    session.close()

    resp = client.get("/etebs/status", headers=_auth(staff, firm))
    assert resp.status_code == 200
    body = resp.json()
    assert body["connected"] is False
    assert body["token_set_at"] is not None  # shows the old timestamp


def test_status_denied_for_client(client, admin_engine):
    firm, _, client_user = _seed(admin_engine)
    resp = client.get("/etebs/status", headers=_auth(client_user, firm))
    assert resp.status_code == 403


# --- POST /etebs/pull (spec 019, updated for per-firm token) ---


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


def test_pull_returns_400_when_no_token(client, admin_engine):
    firm, staff, _ = _seed(admin_engine)
    with patch.object(settings, "etebs_token", None):
        resp = client.post("/etebs/pull", headers=_auth(staff, firm))
    assert resp.status_code == 400
    assert "token" in resp.json()["detail"].lower()


def test_pull_uses_firm_token_over_env_var(client, admin_engine):
    """When the firm has a token column set, the pull endpoint should
    succeed even if the env var is unset."""
    firm, staff, _ = _seed(admin_engine)
    # Set the firm's token via the API.
    client.post(
        "/etebs/token",
        json={"token": "firm-specific-token"},
        headers=_auth(staff, firm),
    )
    with (
        patch.object(settings, "etebs_token", None),
        patch("app.tasks.pull_etebs_notifications") as mock_task,
    ):
        mock_task.configure.return_value.defer = MagicMock()
        resp = client.post("/etebs/pull", headers=_auth(staff, firm))
    assert resp.status_code == 202


def test_pull_denied_for_client(client, admin_engine):
    firm, _, client_user = _seed(admin_engine)
    with patch.object(settings, "etebs_token", "test-token"):
        resp = client.post("/etebs/pull", headers=_auth(client_user, firm))
    assert resp.status_code == 403


# --- GET /etebs/inbox (spec 025) ---


def test_inbox_returns_tebligat_rows(client, admin_engine):
    firm, staff = _seed_with_tebligat(
        admin_engine, "Inbox Firm", "EVR-001", "2024/0001", applicant="ACME Corp"
    )
    resp = client.get("/etebs/inbox", headers=_auth(staff, firm))
    assert resp.status_code == 200
    rows = resp.json()
    assert len(rows) == 1
    assert rows[0]["evrak_no"] == "EVR-001"
    assert rows[0]["dosya_no"] == "2024/0001"
    assert rows[0]["applicant"] == "ACME Corp"
    assert rows[0]["file_id"] is not None
    assert rows[0]["review_state"] == "needs_review"  # pending, no action_hint


def test_inbox_is_firm_scoped(client, admin_engine):
    """Firm A's tebliğ are invisible to firm B (RLS)."""
    firm_a, staff_a = _seed_with_tebligat(
        admin_engine, "Firm A", "EVR-A", "2024/0001"
    )
    firm_b, staff_b = _seed_with_tebligat(
        admin_engine, "Firm B", "EVR-B", "2024/0002"
    )

    resp_a = client.get("/etebs/inbox", headers=_auth(staff_a, firm_a))
    assert resp_a.status_code == 200
    rows_a = resp_a.json()
    assert len(rows_a) == 1
    assert rows_a[0]["evrak_no"] == "EVR-A"

    resp_b = client.get("/etebs/inbox", headers=_auth(staff_b, firm_b))
    assert resp_b.status_code == 200
    rows_b = resp_b.json()
    assert len(rows_b) == 1
    assert rows_b[0]["evrak_no"] == "EVR-B"


def test_inbox_denied_for_client(client, admin_engine):
    firm, _, client_user = _seed(admin_engine)
    resp = client.get("/etebs/inbox", headers=_auth(client_user, firm))
    assert resp.status_code == 403


def test_inbox_empty_when_no_tebligat(client, admin_engine):
    firm, staff, _ = _seed(admin_engine)
    resp = client.get("/etebs/inbox", headers=_auth(staff, firm))
    assert resp.status_code == 200
    assert resp.json() == []
