"""Draft review workflow: edit/approve/reject (spec 016).

Seeds a firm with a staff user, a client, a file, and a draft in various
statuses. The draft is created directly via the ORM (bypassing the
Procrastinate task) so the tests don't depend on a running worker.
"""

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.core.settings import settings
from app.main import app
from app.models import AIDraft, Firm, PatentFile, User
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


def _seed(admin_engine, draft_status="ready", output_text="AI generated text."):
    """Seed firm + staff + client + file + one draft in the given status."""
    session = Session(admin_engine, expire_on_commit=False)
    firm_a = Firm(name="Firm A")
    firm_b = Firm(name="Firm B")
    session.add_all([firm_a, firm_b])
    session.flush()
    staff_a = User(
        firm_id=firm_a.id, email="staff@a.com", password_hash=hash_password("test123456")
    )
    client_a = User(
        firm_id=firm_a.id,
        email="client@a.com",
        password_hash=hash_password("test123456"),
        role=CLIENT_ROLE,
    )
    staff_b = User(
        firm_id=firm_b.id, email="staff@b.com", password_hash=hash_password("test123456")
    )
    session.add_all([staff_a, client_a, staff_b])
    session.flush()

    file_a = PatentFile(firm_id=firm_a.id, application_no="2024/0001", title="Test")
    session.add(file_a)
    session.flush()

    draft = AIDraft(
        firm_id=firm_a.id,
        file_id=file_a.id,
        template_name="itiraz",
        input_params={},
        output_text=output_text if draft_status != "pending" else None,
        status=draft_status,
        created_by=staff_a.id,
    )
    session.add(draft)
    session.commit()

    result = (firm_a, staff_a, client_a, file_a, draft, firm_b, staff_b)
    session.close()
    return result


def _auth(user, firm):
    return {"Authorization": f"Bearer {create_access_token(user_id=user.id, firm_id=firm.id)}"}


def _audit_events(admin_engine, firm_id, action):
    with Session(admin_engine) as s:
        return s.execute(
            text(
                "SELECT action, target_type, target_id, metadata "
                "FROM audit_events WHERE firm_id = :fid AND action = :action"
            ),
            {"fid": str(firm_id), "action": action},
        ).all()


# --- Approve / reject ---


def test_approve_ready_draft(client, admin_engine):
    firm_a, staff_a, _, _, draft, _, _ = _seed(admin_engine)
    resp = client.patch(
        f"/drafts/{draft.id}",
        headers=_auth(staff_a, firm_a),
        json={"status": "approved"},
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "approved"
    events = _audit_events(admin_engine, firm_a.id, "draft.approved")
    assert len(events) == 1
    assert events[0].metadata["edited"] is False


def test_reject_ready_draft(client, admin_engine):
    firm_a, staff_a, _, _, draft, _, _ = _seed(admin_engine)
    resp = client.patch(
        f"/drafts/{draft.id}",
        headers=_auth(staff_a, firm_a),
        json={"status": "rejected"},
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "rejected"
    events = _audit_events(admin_engine, firm_a.id, "draft.rejected")
    assert len(events) == 1


# --- Edit without status change ---


def test_edit_text_without_status_stays_ready(client, admin_engine):
    firm_a, staff_a, _, _, draft, _, _ = _seed(admin_engine)
    resp = client.patch(
        f"/drafts/{draft.id}",
        headers=_auth(staff_a, firm_a),
        json={"output_text": "Edited text."},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ready"
    assert body["output_text"] == "Edited text."
    # No audit event for a save-without-status.
    assert _audit_events(admin_engine, firm_a.id, "draft.approved") == []
    assert _audit_events(admin_engine, firm_a.id, "draft.rejected") == []


# --- Approve with edited text ---


def test_approve_with_edited_text_stores_edited_version(client, admin_engine):
    firm_a, staff_a, _, _, draft, _, _ = _seed(admin_engine)
    resp = client.patch(
        f"/drafts/{draft.id}",
        headers=_auth(staff_a, firm_a),
        json={"status": "approved", "output_text": "Final edited version."},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "approved"
    assert body["output_text"] == "Final edited version."
    events = _audit_events(admin_engine, firm_a.id, "draft.approved")
    assert events[0].metadata["edited"] is True


# --- Precondition: pending/failed cannot be approved ---


def test_approve_pending_draft_returns_409(client, admin_engine):
    firm_a, staff_a, _, _, draft, _, _ = _seed(admin_engine, draft_status="pending")
    resp = client.patch(
        f"/drafts/{draft.id}",
        headers=_auth(staff_a, firm_a),
        json={"status": "approved"},
    )
    assert resp.status_code == 409


def test_approve_failed_draft_returns_409(client, admin_engine):
    firm_a, staff_a, _, _, draft, _, _ = _seed(admin_engine, draft_status="failed")
    resp = client.patch(
        f"/drafts/{draft.id}",
        headers=_auth(staff_a, firm_a),
        json={"status": "approved"},
    )
    assert resp.status_code == 409


def test_reject_pending_draft_returns_409(client, admin_engine):
    firm_a, staff_a, _, _, draft, _, _ = _seed(admin_engine, draft_status="pending")
    resp = client.patch(
        f"/drafts/{draft.id}",
        headers=_auth(staff_a, firm_a),
        json={"status": "rejected"},
    )
    assert resp.status_code == 409


# --- Re-approve after edit on an already-approved draft ---


def test_reapprove_after_edit(client, admin_engine):
    firm_a, staff_a, _, _, draft, _, _ = _seed(admin_engine, draft_status="approved")
    resp = client.patch(
        f"/drafts/{draft.id}",
        headers=_auth(staff_a, firm_a),
        json={"status": "approved", "output_text": "Re-edited and re-approved."},
    )
    assert resp.status_code == 200
    assert resp.json()["output_text"] == "Re-edited and re-approved."


# --- GET single draft ---


def test_get_single_draft(client, admin_engine):
    firm_a, staff_a, _, _, draft, _, _ = _seed(admin_engine)
    resp = client.get(f"/drafts/{draft.id}", headers=_auth(staff_a, firm_a))
    assert resp.status_code == 200
    assert resp.json()["id"] == str(draft.id)


def test_get_nonexistent_draft_returns_404(client, admin_engine):
    firm_a, staff_a, _, _, _, _, _ = _seed(admin_engine)
    resp = client.get(
        f"/drafts/{uuid.uuid4()}", headers=_auth(staff_a, firm_a)
    )
    assert resp.status_code == 404


# --- Access control ---


def test_client_cannot_review_draft(client, admin_engine):
    firm_a, _, client_a, _, draft, _, _ = _seed(admin_engine)
    resp = client.patch(
        f"/drafts/{draft.id}",
        headers=_auth(client_a, firm_a),
        json={"status": "approved"},
    )
    assert resp.status_code == 403


def test_cross_firm_draft_returns_404(client, admin_engine):
    firm_a, _, _, _, draft, firm_b, staff_b = _seed(admin_engine)
    # Firm B's staff tries to access firm A's draft -- RLS hides it, 404.
    resp = client.patch(
        f"/drafts/{draft.id}",
        headers=_auth(staff_b, firm_b),
        json={"status": "approved"},
    )
    assert resp.status_code == 404


def test_client_cannot_get_draft(client, admin_engine):
    firm_a, _, client_a, _, draft, _, _ = _seed(admin_engine)
    resp = client.get(f"/drafts/{draft.id}", headers=_auth(client_a, firm_a))
    assert resp.status_code == 403
