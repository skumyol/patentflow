"""Manual deadline create/edit (spec 013).

The RLS and 403/404 behaviour lives here, not in a unit test -- the routes
are thin, and the point is that a foreign firm's file/deadline is a 404
under RLS, not an app-level filter. Seeds one firm with staff + client + two
files, and a second firm to assert cross-firm isolation.
"""

import uuid
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.core.settings import settings
from app.main import app
from app.models import Deadline, Firm, PatentFile, User
from app.security import CLIENT_ROLE, create_access_token, hash_password
from tests.conftest import TABLES_IN_DELETE_ORDER, requires_disposable_db

pytestmark = requires_disposable_db

TODAY = date(2026, 8, 6)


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
    """Firm A: staff + client + two files. Firm B: staff + one file."""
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

    file_a1 = PatentFile(firm_id=firm_a.id, application_no="2024/A0001", title="A1")
    file_a2 = PatentFile(firm_id=firm_a.id, application_no="2024/A0002", title="A2")
    file_b1 = PatentFile(firm_id=firm_b.id, application_no="2024/B0001", title="B1")
    session.add_all([file_a1, file_a2, file_b1])
    session.flush()
    session.commit()
    session.close()
    return firm_a, staff_a, client_a, file_a1, file_a2, firm_b, staff_b, file_b1


def _auth(user, firm):
    return {"Authorization": f"Bearer {create_access_token(user_id=user.id, firm_id=firm.id)}"}


def _count_deadlines(admin_engine):
    with Session(admin_engine) as s:
        return s.execute(text("SELECT count(*) FROM deadlines")).scalar_one()


def test_create_then_visible_in_file_and_list(client, admin_engine):
    firm_a, staff_a, _, file_a1, _, _, _, _ = _seed(admin_engine)
    headers = _auth(staff_a, firm_a)

    resp = client.post(
        f"/files/{file_a1.id}/deadlines",
        headers=headers,
        json={"deadline_type": "Yenileme", "due_date": "2026-12-31", "description": "4. yıl"},
    )
    assert resp.status_code == 201, resp.text
    created = resp.json()
    assert created["deadline_type"] == "Yenileme"
    assert created["status"] == "pending"
    new_id = created["id"]

    # Appears in the file detail and the cross-file list.
    file_detail = client.get(f"/files/{file_a1.id}", headers=headers).json()
    assert any(d["id"] == new_id for d in file_detail["deadlines"])
    deadlines_list = client.get("/deadlines", headers=headers).json()
    assert any(d["id"] == new_id for d in deadlines_list)


def test_update_changes_fields_and_preserves_unset(client, admin_engine):
    firm_a, staff_a, _, file_a1, _, _, _, _ = _seed(admin_engine)
    headers = _auth(staff_a, firm_a)

    created = client.post(
        f"/files/{file_a1.id}/deadlines",
        headers=headers,
        json={"deadline_type": "İtiraz", "due_date": "2026-09-01", "description": "ilk"},
    ).json()

    # Patch due_date and status; omit description -> it must be preserved.
    resp = client.patch(
        f"/deadlines/{created['id']}",
        headers=headers,
        json={"due_date": "2026-10-15", "status": "completed"},
    )
    assert resp.status_code == 200, resp.text
    updated = resp.json()
    assert updated["due_date"] == "2026-10-15"
    assert updated["status"] == "completed"
    assert updated["description"] == "ilk"
    assert updated["deadline_type"] == "İtiraz"


def test_invalid_status_on_create_returns_422_and_creates_nothing(client, admin_engine):
    firm_a, staff_a, _, file_a1, _, _, _, _ = _seed(admin_engine)
    headers = _auth(staff_a, firm_a)

    before = _count_deadlines(admin_engine)
    resp = client.post(
        f"/files/{file_a1.id}/deadlines",
        headers=headers,
        json={"deadline_type": "x", "due_date": "2026-12-31", "status": "foo"},
    )
    assert resp.status_code == 422
    assert _count_deadlines(admin_engine) == before


def test_invalid_status_on_update_returns_422(client, admin_engine):
    firm_a, staff_a, _, file_a1, _, _, _, _ = _seed(admin_engine)
    headers = _auth(staff_a, firm_a)
    created = client.post(
        f"/files/{file_a1.id}/deadlines",
        headers=headers,
        json={"deadline_type": "x", "due_date": "2026-12-31"},
    ).json()

    resp = client.patch(
        f"/deadlines/{created['id']}", headers=headers, json={"status": "foo"}
    )
    assert resp.status_code == 422


def test_patch_ignores_file_id_and_firm_id_in_body(client, admin_engine):
    """There is no such field on DeadlineUpdate, so sending them must not move
    the deadline to another file or firm."""
    firm_a, staff_a, _, file_a1, file_a2, _, _, _ = _seed(admin_engine)
    headers = _auth(staff_a, firm_a)
    created = client.post(
        f"/files/{file_a1.id}/deadlines",
        headers=headers,
        json={"deadline_type": "x", "due_date": "2026-12-31"},
    ).json()

    resp = client.patch(
        f"/deadlines/{created['id']}",
        headers=headers,
        json={"file_id": str(file_a2.id), "firm_id": str(uuid.uuid4())},
    )
    assert resp.status_code == 200, resp.text
    # The deadline still belongs to file_a1 / firm_a.
    with Session(admin_engine) as s:
        row = s.get(Deadline, uuid.UUID(created["id"]))
        assert row.file_id == file_a1.id
        assert row.firm_id == firm_a.id


def test_cross_firm_file_id_is_404(client, admin_engine):
    firm_a, staff_a, _, _, _, firm_b, _, file_b1 = _seed(admin_engine)
    headers = _auth(staff_a, firm_a)

    resp = client.post(
        f"/files/{file_b1.id}/deadlines",
        headers=headers,
        json={"deadline_type": "x", "due_date": "2026-12-31"},
    )
    assert resp.status_code == 404


def test_cross_firm_deadline_id_is_404(client, admin_engine):
    firm_a, staff_a, _, file_a1, _, firm_b, staff_b, file_b1 = _seed(admin_engine)
    # Firm B creates a deadline on its own file.
    b_headers = _auth(staff_b, firm_b)
    b_deadline = client.post(
        f"/files/{file_b1.id}/deadlines",
        headers=b_headers,
        json={"deadline_type": "x", "due_date": "2026-12-31"},
    ).json()

    # Firm A tries to patch it -> 404 (RLS hides it).
    a_headers = _auth(staff_a, firm_a)
    resp = client.patch(
        f"/deadlines/{b_deadline['id']}", headers=a_headers, json={"status": "completed"}
    )
    assert resp.status_code == 404


def test_client_cannot_create(client, admin_engine):
    firm_a, _, client_a, file_a1, _, _, _, _ = _seed(admin_engine)
    headers = _auth(client_a, firm_a)

    resp = client.post(
        f"/files/{file_a1.id}/deadlines",
        headers=headers,
        json={"deadline_type": "x", "due_date": "2026-12-31"},
    )
    assert resp.status_code == 403


def test_client_cannot_edit_existing(client, admin_engine):
    firm_a, staff_a, client_a, file_a1, _, _, _, _ = _seed(admin_engine)
    staff_headers = _auth(staff_a, firm_a)
    created = client.post(
        f"/files/{file_a1.id}/deadlines",
        headers=staff_headers,
        json={"deadline_type": "x", "due_date": "2026-12-31"},
    ).json()

    client_headers = _auth(client_a, firm_a)
    resp = client.patch(
        f"/deadlines/{created['id']}", headers=client_headers, json={"status": "completed"}
    )
    assert resp.status_code == 403


def test_manual_deadline_visible_to_client_in_portal(client, admin_engine):
    """A manually created deadline on a client's file is visible to that
    client via GET /portal/files -- the read path is not staff-gated, only the
    writes are."""
    firm_a, staff_a, client_a, file_a1, _, _, _, _ = _seed(admin_engine)
    # Attach the client to the file so the portal shows it.
    staff_headers = _auth(staff_a, firm_a)
    client.patch(
        f"/files/{file_a1.id}/client", headers=staff_headers, json={"client_user_id": str(client_a.id)}
    )
    created = client.post(
        f"/files/{file_a1.id}/deadlines",
        headers=staff_headers,
        json={"deadline_type": "Yenileme", "due_date": "2026-12-31"},
    ).json()

    client_headers = _auth(client_a, firm_a)
    portal = client.get("/portal/files", headers=client_headers).json()
    assert any(d["id"] == created["id"] for f in portal for d in f["deadlines"])
