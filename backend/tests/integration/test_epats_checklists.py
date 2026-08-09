"""Integration tests for EPATS workflow helper (spec 031).

Tests checklist creation with template items, item toggling, filing
recording, cancellation, RLS isolation, and auth gating.
"""

from datetime import date

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models import AuditEvent, EpatsChecklist, Firm, PatentFile, User
from app.security import create_access_token, hash_password
from tests.conftest import requires_disposable_db, wipe_all

pytestmark = requires_disposable_db


@pytest.fixture
def admin_engine():
    from sqlalchemy import create_engine
    from app.core.settings import settings
    engine = create_engine(settings.migration_database_url, pool_pre_ping=True)
    yield engine
    engine.dispose()


@pytest.fixture(autouse=True)
def _clean_db(admin_engine):
    wipe_all(admin_engine)
    yield
    wipe_all(admin_engine)


def _seed(admin_engine, firm_name="Test Firm"):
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
    session.flush()
    file = PatentFile(
        firm_id=firm.id,
        application_no="2020/12345",
        title="Test Patent",
        filing_date=date(2020, 6, 15),
        ip_type="patent",
    )
    session.add(file)
    session.commit()
    session.close()
    return firm, staff, file


def _auth(user, firm):
    return {"Authorization": f"Bearer {create_access_token(user_id=user.id, firm_id=firm.id)}"}


# --- Creation ---


def test_create_checklist_seeds_template_items(admin_engine, client):
    """POST with action_type='search_request' creates 4 items."""
    firm, staff, file = _seed(admin_engine)
    headers = _auth(staff, firm)

    r = client.post(
        "/api/epats-checklists",
        json={
            "file_id": str(file.id),
            "action_type": "search_request",
            "title": "Araştırma raporu talebi",
        },
        headers=headers,
    )
    assert r.status_code == 201
    cl = r.json()
    assert cl["action_type"] == "search_request"
    assert cl["status"] == "preparing"
    assert len(cl["items"]) == 4
    assert cl["items"][0]["label"] == "Vekaletname (yetki belgesi)"
    assert cl["items"][0]["is_checked"] is False


def test_create_checklist_invalid_action_type_422(admin_engine, client):
    """POST with action_type='unknown' returns 422."""
    firm, staff, file = _seed(admin_engine)
    headers = _auth(staff, firm)

    r = client.post(
        "/api/epats-checklists",
        json={
            "file_id": str(file.id),
            "action_type": "unknown",
            "title": "Test",
        },
        headers=headers,
    )
    assert r.status_code == 422


def test_create_checklist_creates_audit_event(admin_engine, client):
    """Creating a checklist records an epats.checklist.create audit event."""
    firm, staff, file = _seed(admin_engine)
    headers = _auth(staff, firm)

    client.post(
        "/api/epats-checklists",
        json={
            "file_id": str(file.id),
            "action_type": "search_request",
            "title": "Test",
        },
        headers=headers,
    )
    session = Session(admin_engine, expire_on_commit=False)
    session.execute(text("SET LOCAL row_security = off"))
    events = session.query(AuditEvent).filter(AuditEvent.action == "epats.checklist.create").all()
    session.close()
    assert len(events) == 1


# --- Listing ---


def test_list_checklists_by_file(admin_engine, client):
    """GET returns checklists for the file."""
    firm, staff, file = _seed(admin_engine)
    headers = _auth(staff, firm)

    client.post(
        "/api/epats-checklists",
        json={"file_id": str(file.id), "action_type": "search_request", "title": "First"},
        headers=headers,
    )
    client.post(
        "/api/epats-checklists",
        json={"file_id": str(file.id), "action_type": "examination_request", "title": "Second"},
        headers=headers,
    )

    r = client.get(f"/api/epats-checklists?file_id={file.id}", headers=headers)
    assert r.status_code == 200
    checklists = r.json()
    assert len(checklists) == 2
    # Most recent first (created_at desc)
    assert checklists[0]["title"] == "Second"


def test_list_checklists_empty(admin_engine, client):
    """GET for a file with no checklists returns empty list."""
    firm, staff, file = _seed(admin_engine)
    headers = _auth(staff, firm)

    r = client.get(f"/api/epats-checklists?file_id={file.id}", headers=headers)
    assert r.status_code == 200
    assert r.json() == []


# --- Item toggling ---


def test_toggle_item_sets_checked_at(admin_engine, client):
    """PATCH sets is_checked=True and checked_at is not null."""
    firm, staff, file = _seed(admin_engine)
    headers = _auth(staff, firm)

    r = client.post(
        "/api/epats-checklists",
        json={"file_id": str(file.id), "action_type": "search_request", "title": "Test"},
        headers=headers,
    )
    cl = r.json()
    item_id = cl["items"][0]["id"]

    r2 = client.patch(
        f"/api/epats-checklists/{cl['id']}/items/{item_id}",
        json={"is_checked": True},
        headers=headers,
    )
    assert r2.status_code == 200
    assert r2.json()["is_checked"] is True
    assert r2.json()["checked_at"] is not None


def test_toggle_item_uncheck_clears_checked_at(admin_engine, client):
    """PATCH with is_checked=False clears checked_at."""
    firm, staff, file = _seed(admin_engine)
    headers = _auth(staff, firm)

    r = client.post(
        "/api/epats-checklists",
        json={"file_id": str(file.id), "action_type": "search_request", "title": "Test"},
        headers=headers,
    )
    cl = r.json()
    item_id = cl["items"][0]["id"]

    client.patch(
        f"/api/epats-checklists/{cl['id']}/items/{item_id}",
        json={"is_checked": True},
        headers=headers,
    )
    r2 = client.patch(
        f"/api/epats-checklists/{cl['id']}/items/{item_id}",
        json={"is_checked": False},
        headers=headers,
    )
    assert r2.json()["is_checked"] is False
    assert r2.json()["checked_at"] is None


# --- Filing ---


def test_record_filing_sets_status_and_audits(admin_engine, client):
    """POST /file sets status='filed' and creates an audit event."""
    firm, staff, file = _seed(admin_engine)
    headers = _auth(staff, firm)

    r = client.post(
        "/api/epats-checklists",
        json={"file_id": str(file.id), "action_type": "search_request", "title": "Test"},
        headers=headers,
    )
    cl_id = r.json()["id"]

    r2 = client.post(
        f"/api/epats-checklists/{cl_id}/file",
        json={"filed_date": "2026-08-09"},
        headers=headers,
    )
    assert r2.status_code == 200
    assert r2.json()["status"] == "filed"
    assert r2.json()["filed_date"] == "2026-08-09"

    session = Session(admin_engine, expire_on_commit=False)
    session.execute(text("SET LOCAL row_security = off"))
    events = session.query(AuditEvent).filter(AuditEvent.action == "epats.checklist.filed").all()
    session.close()
    assert len(events) == 1


# --- Cancellation ---


def test_cancel_checklist(admin_engine, client):
    """DELETE sets status='cancelled'."""
    firm, staff, file = _seed(admin_engine)
    headers = _auth(staff, firm)

    r = client.post(
        "/api/epats-checklists",
        json={"file_id": str(file.id), "action_type": "search_request", "title": "Test"},
        headers=headers,
    )
    cl_id = r.json()["id"]

    r2 = client.delete(f"/api/epats-checklists/{cl_id}", headers=headers)
    assert r2.status_code == 200
    assert r2.json()["status"] == "cancelled"


# --- RLS isolation ---


def test_rls_isolation(admin_engine, client):
    """Firm A's checklists are not visible to Firm B."""
    firm_a, staff_a, file_a = _seed(admin_engine, "Firm A")
    firm_b, staff_b, _ = _seed(admin_engine, "Firm B")
    headers_a = _auth(staff_a, firm_a)
    headers_b = _auth(staff_b, firm_b)

    client.post(
        "/api/epats-checklists",
        json={"file_id": str(file_a.id), "action_type": "search_request", "title": "A's checklist"},
        headers=headers_a,
    )

    # Firm B cannot see Firm A's checklists
    r = client.get(f"/api/epats-checklists?file_id={file_a.id}", headers=headers_b)
    assert r.status_code == 200
    assert r.json() == []


# --- Auth gating ---


def test_non_staff_cannot_access(admin_engine, client):
    """Client token gets 403."""
    session = Session(admin_engine, expire_on_commit=False)
    firm = Firm(name="Test Firm")
    session.add(firm)
    session.flush()
    client_user = User(
        firm_id=firm.id,
        email="client@test.com",
        password_hash=hash_password("test123456"),
        role="client",
    )
    session.add(client_user)
    session.commit()
    session.close()

    headers = {"Authorization": f"Bearer {create_access_token(user_id=client_user.id, firm_id=firm.id)}"}
    r = client.get("/api/epats-checklists?file_id=00000000-0000-0000-0000-000000000000", headers=headers)
    assert r.status_code == 403
