"""Audit log: write points, RLS, and the read route (spec 014).

Seeds one firm with staff + client + files and a second firm for cross-firm
isolation. The two assertions that matter most: (1) a failed action leaves no
audit row -- the helper shares the caller's transaction, so a rollback drops
it; (2) a client session sees zero rows at the DB level (the ADR-0007
staff-only policy clause), not just a 403 from the route.
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.core.database import engine as rls_engine
from app.core.settings import settings
from app.main import app
from app.models import Firm, PatentFile, User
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
    firm_a = Firm(name="Firm A")
    firm_b = Firm(name="Firm B")
    session.add_all([firm_a, firm_b])
    session.flush()

    staff_a = User(firm_id=firm_a.id, email="staff@a.com", password_hash=hash_password("test123456"))
    client_a = User(
        firm_id=firm_a.id,
        email="client@a.com",
        password_hash=hash_password("test123456"),
        role=CLIENT_ROLE,
    )
    staff_b = User(firm_id=firm_b.id, email="staff@b.com", password_hash=hash_password("test123456"))
    session.add_all([staff_a, client_a, staff_b])

    file_a = PatentFile(firm_id=firm_a.id, application_no="2024/A0001", title="A")
    session.add_all([file_a])
    session.commit()
    session.close()
    return firm_a, staff_a, client_a, file_a, firm_b, staff_b


def _auth(user, firm):
    return {"Authorization": f"Bearer {create_access_token(user_id=user.id, firm_id=firm.id)}"}


def _audit_count(admin_engine):
    with Session(admin_engine) as s:
        return s.execute(text("SELECT count(*) FROM audit_events")).scalar_one()


def _events(admin_engine, firm_id):
    with Session(admin_engine) as s:
        return s.execute(
            text("SELECT action, target_type, target_id, metadata FROM audit_events WHERE firm_id = :fid"),
            {"fid": str(firm_id)},
        ).all()


def test_file_create_logs(client, admin_engine):
    firm_a, staff_a, _, _, _, _ = _seed(admin_engine)
    resp = client.post(
        "/files",
        headers=_auth(staff_a, firm_a),
        json={"application_no": "2024/A0099", "title": "new"},
    )
    assert resp.status_code == 201
    rows = _events(admin_engine, firm_a.id)
    assert any(r.action == "file.create" and r.target_type == "patent_file" for r in rows)


def test_file_update_logs_changed_fields(client, admin_engine):
    firm_a, staff_a, _, file_a, _, _ = _seed(admin_engine)
    client.patch(
        f"/files/{file_a.id}",
        headers=_auth(staff_a, firm_a),
        json={"status": "closed", "title": "renamed"},
    )
    rows = _events(admin_engine, firm_a.id)
    update = [r for r in rows if r.action == "file.update"][0]
    assert set(update.metadata["fields"]) == {"status", "title"}


def test_document_upload_logs(client, admin_engine):
    firm_a, staff_a, _, file_a, _, _ = _seed(admin_engine)
    resp = client.post(
        f"/files/{file_a.id}/documents",
        headers=_auth(staff_a, firm_a),
        files={"file": ("letter.png", b"\x89PNG\r\n\x1a\n", "image/png")},
    )
    assert resp.status_code == 201
    rows = _events(admin_engine, firm_a.id)
    assert any(r.action == "document.upload" and r.target_type == "document" for r in rows)


def test_deadline_create_and_update_log(client, admin_engine):
    firm_a, staff_a, _, file_a, _, _ = _seed(admin_engine)
    headers = _auth(staff_a, firm_a)
    created = client.post(
        f"/files/{file_a.id}/deadlines",
        headers=headers,
        json={"deadline_type": "Yenileme", "due_date": "2026-12-31"},
    ).json()
    client.patch(
        f"/deadlines/{created['id']}", headers=headers, json={"status": "completed"}
    )
    rows = _events(admin_engine, firm_a.id)
    actions = {(r.action, r.target_type) for r in rows}
    assert ("deadline.create", "deadline") in actions
    assert ("deadline.update", "deadline") in actions


def test_draft_create_logs(client, admin_engine):
    firm_a, staff_a, _, file_a, _, _ = _seed(admin_engine)
    resp = client.post(
        f"/files/{file_a.id}/drafts",
        headers=_auth(staff_a, firm_a),
        json={"template_name": "itiraz", "params": {}},
    )
    assert resp.status_code == 201
    rows = _events(admin_engine, firm_a.id)
    assert any(r.action == "draft.create" and r.target_type == "ai_draft" for r in rows)


def test_client_create_logs(client, admin_engine):
    firm_a, staff_a, _, _, _, _ = _seed(admin_engine)
    resp = client.post(
        "/clients",
        headers=_auth(staff_a, firm_a),
        json={"email": "newc@a.com", "password": "test123456"},
    )
    assert resp.status_code == 201
    rows = _events(admin_engine, firm_a.id)
    assert any(r.action == "client.create" and r.target_type == "user" for r in rows)


def test_file_assign_client_logs(client, admin_engine):
    firm_a, staff_a, client_a, file_a, _, _ = _seed(admin_engine)
    client.patch(
        f"/files/{file_a.id}/client",
        headers=_auth(staff_a, firm_a),
        json={"client_user_id": str(client_a.id)},
    )
    rows = _events(admin_engine, firm_a.id)
    assert any(r.action == "file.assign_client" for r in rows)


def test_password_change_logs_no_password_material(client, admin_engine):
    firm_a, staff_a, _, _, _, _ = _seed(admin_engine)
    client.post(
        "/auth/change-password",
        headers=_auth(staff_a, firm_a),
        json={"current_password": "test123456", "new_password": "newpass123"},
    )
    rows = _events(admin_engine, firm_a.id)
    pw = [r for r in rows if r.action == "password.change"][0]
    assert pw.target_type == "user"
    assert r_metadata_empty(pw)


def r_metadata_empty(row):
    import json

    meta = row.metadata if isinstance(row.metadata, dict) else json.loads(row.metadata)
    return meta == {}


def test_failed_action_logs_nothing(client, admin_engine):
    """A 422/409 must not produce an audit row -- the helper shares the
    caller's transaction, and get_db rolls it back on the exception."""
    firm_a, staff_a, _, _, _, _ = _seed(admin_engine)
    before = _audit_count(admin_engine)
    # Missing required application_no -> 422, no row created.
    client.post("/files", headers=_auth(staff_a, firm_a), json={"title": "x"})
    # Duplicate client email -> 409, no row.
    client.post(
        "/clients",
        headers=_auth(staff_a, firm_a),
        json={"email": "client@a.com", "password": "test123456"},
    )
    assert _audit_count(admin_engine) == before


def test_get_audit_filters(client, admin_engine):
    firm_a, staff_a, _, file_a, _, _ = _seed(admin_engine)
    headers = _auth(staff_a, firm_a)
    # Create a file (file.create) and a deadline (deadline.create).
    client.post("/files", headers=headers, json={"application_no": "2024/A0050", "title": "x"})
    client.post(
        f"/files/{file_a.id}/deadlines",
        headers=headers,
        json={"deadline_type": "x", "due_date": "2026-12-31"},
    )

    by_type = client.get("/audit?target_type=deadline", headers=headers).json()
    assert all(r["target_type"] == "deadline" for r in by_type)
    assert any(r["action"] == "deadline.create" for r in by_type)

    by_action = client.get("/audit?action=file.create", headers=headers).json()
    assert all(r["action"] == "file.create" for r in by_action)

    by_target = client.get(
        f"/audit?target_id={file_a.id}&target_type=patent_file", headers=headers
    ).json()
    assert all(r["target_id"] == str(file_a.id) for r in by_target)


def test_get_audit_newest_first(client, admin_engine):
    firm_a, staff_a, _, _, _, _ = _seed(admin_engine)
    headers = _auth(staff_a, firm_a)
    client.post("/files", headers=headers, json={"application_no": "2024/A0050", "title": "x"})
    client.post("/files", headers=headers, json={"application_no": "2024/A0051", "title": "y"})

    body = client.get("/audit", headers=headers).json()
    # created_at descending: the second file.create is newer than the first.
    creates = [r for r in body if r["action"] == "file.create"]
    assert creates[0]["created_at"] >= creates[1]["created_at"]


def test_client_get_audit_returns_403(client, admin_engine):
    firm_a, _, client_a, _, _, _ = _seed(admin_engine)
    resp = client.get("/audit", headers=_auth(client_a, firm_a))
    assert resp.status_code == 403


def test_client_sees_zero_audit_rows_at_db_level(client, admin_engine):
    """The ADR-0007 assertion: even though the firm has audit events, a
    client session querying audit_events through the RLS-restricted engine
    returns zero rows. The route 403 is not the only defence; the policy is."""
    firm_a, staff_a, client_a, _, _, _ = _seed(admin_engine)
    # Generate at least one event.
    client.post(
        "/files", headers=_auth(staff_a, firm_a), json={"application_no": "2024/A0050", "title": "x"}
    )
    assert _audit_count(admin_engine) > 0

    with Session(rls_engine) as s:
        s.execute(text("SELECT set_config('app.firm_id', :fid, true)"), {"fid": str(firm_a.id)})
        s.execute(
            text("SELECT set_config('app.client_user_id', :cid, true)"), {"cid": str(client_a.id)}
        )
        count = s.execute(text("SELECT count(*) FROM audit_events")).scalar_one()
    assert count == 0


def test_cross_firm_isolation(client, admin_engine):
    firm_a, staff_a, _, _, firm_b, staff_b = _seed(admin_engine)
    client.post(
        "/files", headers=_auth(staff_a, firm_a), json={"application_no": "2024/A0050", "title": "x"}
    )
    # Firm B sees none of firm A's events.
    body = client.get("/audit", headers=_auth(staff_b, firm_b)).json()
    assert body == []
    assert _events(admin_engine, firm_b.id) == []
