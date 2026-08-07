"""Reports dashboard: firm scoping, access control, edge cases (spec 018).

Seeds two firms with different data profiles and verifies that /reports
returns only the caller's firm's figures, that clients get 403, and that
the edge cases (no drafts, closed deadlines) are handled.
"""

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.core.settings import settings
from app.main import app
from app.models import AIDraft, Deadline, Firm, PatentFile, User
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


def _seed_two_firms(admin_engine):
    """Firm A: 2 active + 1 closed file, 1 overdue + 1 due-soon + 1 cancelled
    deadline, 1 ready + 1 approved + 1 rejected draft.
    Firm B: 1 file, 1 overdue deadline, 1 approved draft — to verify
    cross-firm isolation."""
    today = date.today()
    past = today - timedelta(days=5)
    soon = today + timedelta(days=10)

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

    # Firm A files
    file_a1 = PatentFile(firm_id=firm_a.id, application_no="2024/A001", title="A1", status="active")
    file_a2 = PatentFile(firm_id=firm_a.id, application_no="2024/A002", title="A2", status="active")
    file_a3 = PatentFile(firm_id=firm_a.id, application_no="2024/A003", title="A3", status="closed")
    # Firm B file
    file_b1 = PatentFile(firm_id=firm_b.id, application_no="2024/B001", title="B1", status="active")
    session.add_all([file_a1, file_a2, file_a3, file_b1])
    session.flush()

    # Firm A deadlines
    # overdue (past due, pending)
    session.add(Deadline(firm_id=firm_a.id, file_id=file_a1.id, deadline_type="X", due_date=past, status="pending"))
    # due soon (within 30 days, pending)
    session.add(Deadline(firm_id=firm_a.id, file_id=file_a1.id, deadline_type="Y", due_date=soon, status="pending"))
    # past due but cancelled — must NOT count as overdue
    session.add(Deadline(firm_id=firm_a.id, file_id=file_a2.id, deadline_type="Z", due_date=past, status="cancelled"))
    # Firm B deadline (overdue)
    session.add(Deadline(firm_id=firm_b.id, file_id=file_b1.id, deadline_type="X", due_date=past, status="pending"))

    # Firm A drafts
    session.add(AIDraft(firm_id=firm_a.id, file_id=file_a1.id, template_name="itiraz", status="ready", output_text="r"))
    session.add(AIDraft(firm_id=firm_a.id, file_id=file_a1.id, template_name="email", status="approved", output_text="a"))
    session.add(AIDraft(firm_id=firm_a.id, file_id=file_a2.id, template_name="savunma", status="rejected", output_text="x"))
    # Firm B draft
    session.add(AIDraft(firm_id=firm_b.id, file_id=file_b1.id, template_name="itiraz", status="approved", output_text="b"))

    session.commit()
    session.close()
    return firm_a, staff_a, client_a, firm_b, staff_b


def _auth(user, firm):
    return {"Authorization": f"Bearer {create_access_token(user_id=user.id, firm_id=firm.id)}"}


def test_reports_scoped_to_firm(client, admin_engine):
    """Firm A's report includes only firm A's data — firm B's file/deadline/draft
    are absent from every figure (RLS guarantees this)."""
    firm_a, staff_a, _, _, _ = _seed_two_firms(admin_engine)
    resp = client.get("/reports", headers=_auth(staff_a, firm_a))
    assert resp.status_code == 200
    body = resp.json()

    # Matters: 2 active + 1 closed = 3 total. Firm B's file is not counted.
    assert body["matters_by_status"].get("active", 0) == 2
    assert body["matters_by_status"].get("closed", 0) == 1
    total = sum(body["matters_by_status"].values())
    assert total == 3

    # Overdue: only firm A's pending past-due deadline (1). The cancelled one
    # is excluded. Firm B's overdue deadline is not counted.
    assert body["overdue_deadlines"] == 1

    # Due within 30 days: firm A's soon deadline (1).
    assert body["deadlines_due_within_30_days"] == 1

    # Drafts: 1 ready + 1 approved + 1 rejected = 3. Firm B's draft is absent.
    assert body["ai_drafts_by_state"].get("ready", 0) == 1
    assert body["ai_drafts_by_state"].get("approved", 0) == 1
    assert body["ai_drafts_by_state"].get("rejected", 0) == 1
    total_drafts = sum(body["ai_drafts_by_state"].values())
    assert total_drafts == 3

    # Accepted share: 1 approved / 3 total = ~0.333
    assert abs(body["ai_drafts_accepted_share"] - 1 / 3) < 0.01


def test_reports_denied_for_client(client, admin_engine):
    firm_a, _, client_a, _, _ = _seed_two_firms(admin_engine)
    resp = client.get("/reports", headers=_auth(client_a, firm_a))
    assert resp.status_code == 403


def test_reports_accepted_share_no_divide_by_zero(client, admin_engine):
    """A firm with zero drafts returns 0.0, not a crash."""
    session = Session(admin_engine, expire_on_commit=False)
    firm = Firm(name="Empty Firm")
    session.add(firm)
    session.flush()
    staff = User(
        firm_id=firm.id, email="staff@empty.com", password_hash=hash_password("test123456")
    )
    session.add(staff)
    session.commit()
    session.close()

    resp = client.get("/reports", headers=_auth(staff, firm))
    assert resp.status_code == 200
    body = resp.json()
    assert body["ai_drafts_accepted_share"] == 0.0
    assert body["ai_drafts_by_state"] == {}


def test_reports_overdue_excludes_closed(client, admin_engine):
    """A deadline with a past due_date but cancelled status is not overdue."""
    firm_a, staff_a, _, _, _ = _seed_two_firms(admin_engine)
    resp = client.get("/reports", headers=_auth(staff_a, firm_a))
    body = resp.json()
    # Firm A has 1 overdue (pending, past) + 1 cancelled (past but not pending).
    # The cancelled one must not be in overdue_deadlines.
    assert body["overdue_deadlines"] == 1


def test_reports_empty_firm(client, admin_engine):
    """A firm with no files, no deadlines, no drafts returns all zeros."""
    session = Session(admin_engine, expire_on_commit=False)
    firm = Firm(name="Empty Firm 2")
    session.add(firm)
    session.flush()
    staff = User(
        firm_id=firm.id, email="staff@empty2.com", password_hash=hash_password("test123456")
    )
    session.add(staff)
    session.commit()
    session.close()

    resp = client.get("/reports", headers=_auth(staff, firm))
    assert resp.status_code == 200
    body = resp.json()
    assert body["matters_by_status"] == {}
    assert body["overdue_deadlines"] == 0
    assert body["deadlines_due_within_30_days"] == 0
    assert body["ai_drafts_by_state"] == {}
    assert body["ai_drafts_accepted_share"] == 0.0
