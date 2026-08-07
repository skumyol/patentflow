"""Integration tests for the deadline reminder engine (spec 021).

Tests the full task path: RLS-scoped query, deduplication via email log,
reminder_sent flag, and audit event recording. Uses a disposable Postgres
— same pattern as test_review_queue.py.
"""

import uuid
from datetime import date, timedelta
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.core.settings import settings
from app.main import app
from app.models import AuditEvent, Deadline, Email, Firm, PatentFile, User
from app.security import hash_password
from tests.conftest import TABLES_IN_DELETE_ORDER, requires_disposable_db

pytestmark = requires_disposable_db

TODAY = date(2026, 8, 7)


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def admin_engine():
    return create_engine(settings.migration_database_url, pool_pre_ping=True)


@pytest.fixture
def app_engine():
    # RLS-under-test queries go through the restricted app role — same
    # pattern as test_tenant_isolation.py.
    return create_engine(settings.database_url, pool_pre_ping=True)


@pytest.fixture(autouse=True)
def _mock_procrastinate_defer(monkeypatch):
    """The Procrastinate app isn't opened in tests, so .defer() would
    raise AppNotOpen. Patch it to a no-op — the Email row is still
    created (that happens before defer), which is what the tests verify."""
    from app.tasks import send_email_task
    monkeypatch.setattr(send_email_task, "defer", lambda *a, **kw: None)


@pytest.fixture(autouse=True)
def _clean_db(admin_engine):
    def wipe():
        with admin_engine.begin() as conn:
            for table in TABLES_IN_DELETE_ORDER:
                conn.execute(text(f"DELETE FROM {table}"))

    wipe()
    yield
    wipe()


def _seed_firm_with_deadline(session, firm_name, deadlines_data):
    """One firm, one staff user, one file, and its deadlines.
    deadlines_data: list of (deadline_type, due_date, status)."""
    firm = Firm(name=firm_name)
    session.add(firm)
    session.flush()

    user = User(
        firm_id=firm.id,
        email=f"staff@{firm_name.lower().replace(' ', '')}.com",
        password_hash=hash_password("test123456"),
        role="staff",
    )
    session.add(user)

    file = PatentFile(
        firm_id=firm.id,
        application_no=f"2024/{firm_name[-1]}0001",
        title=f"{firm_name} dosyası",
    )
    session.add(file)
    session.flush()

    deadline_ids = []
    for deadline_type, due_date, status in deadlines_data:
        d = Deadline(
            id=uuid.uuid4(),
            firm_id=firm.id,
            file_id=file.id,
            deadline_type=deadline_type,
            due_date=due_date,
            status=status,
        )
        session.add(d)
        deadline_ids.append(d.id)
    return firm, user, file, deadline_ids


def test_reminder_fires_for_7_day_deadline(admin_engine, app_engine, monkeypatch):
    """A pending deadline due in 7 days triggers a reminder."""
    monkeypatch.setattr(settings, "reminder_days", "30,14,7,1")
    monkeypatch.setattr(settings, "smtp_host", None)  # skip actual SMTP

    session = Session(admin_engine, expire_on_commit=False)
    firm, user, file, [deadline_id] = _seed_firm_with_deadline(
        session, "Firm A", [("itiraz", TODAY + timedelta(days=7), "pending")]
    )
    session.commit()
    session.close()

    # Run the reminder task for this firm.
    from app.tasks import send_deadline_reminders
    send_deadline_reminders.func(str(firm.id))  # call the underlying function directly

    # Verify an email row was created with status='skipped' (no SMTP).
    # Use the app engine (restricted role) so RLS applies.
    session = Session(app_engine)
    session.execute(text("SELECT set_config('app.firm_id', :fid, true)"), {"fid": str(firm.id)})
    emails = session.query(Email).all()
    assert len(emails) == 1
    # Status is 'queued' because we mocked the send task (which would
    # change it to 'skipped' when smtp_host is None). The row existing
    # proves the reminder fired.
    assert emails[0].status == "queued"
    assert emails[0].template_key == "deadline_reminder"
    assert "itiraz" in emails[0].subject

    # Verify reminder_sent was set.
    deadline = session.get(Deadline, deadline_id)
    assert deadline.reminder_sent is True

    # Verify audit event.
    audit = session.query(AuditEvent).filter_by(action="deadline.reminder").first()
    assert audit is not None
    session.close()


def test_no_reminder_for_needs_review(admin_engine, app_engine, monkeypatch):
    """needs_review deadlines do not trigger reminders."""
    monkeypatch.setattr(settings, "reminder_days", "30,14,7,1")
    monkeypatch.setattr(settings, "smtp_host", None)

    session = Session(admin_engine, expire_on_commit=False)
    firm, _, _, _ = _seed_firm_with_deadline(
        session, "Firm B", [("itiraz", TODAY + timedelta(days=7), "needs_review")]
    )
    session.commit()
    session.close()

    from app.tasks import send_deadline_reminders
    send_deadline_reminders.func(str(firm.id))

    session = Session(app_engine)
    session.execute(text("SELECT set_config('app.firm_id', :fid, true)"), {"fid": str(firm.id)})
    emails = session.query(Email).all()
    assert len(emails) == 0
    session.close()


def test_no_reminder_for_completed(admin_engine, app_engine, monkeypatch):
    """Completed deadlines do not trigger reminders."""
    monkeypatch.setattr(settings, "reminder_days", "30,14,7,1")
    monkeypatch.setattr(settings, "smtp_host", None)

    session = Session(admin_engine, expire_on_commit=False)
    firm, _, _, _ = _seed_firm_with_deadline(
        session, "Firm C", [("itiraz", TODAY + timedelta(days=7), "completed")]
    )
    session.commit()
    session.close()

    from app.tasks import send_deadline_reminders
    send_deadline_reminders.func(str(firm.id))

    session = Session(app_engine)
    session.execute(text("SELECT set_config('app.firm_id', :fid, true)"), {"fid": str(firm.id)})
    emails = session.query(Email).all()
    assert len(emails) == 0
    session.close()


def test_deduplication_prevents_duplicate_reminder(admin_engine, app_engine, monkeypatch):
    """Running the task twice for the same deadline doesn't send twice."""
    monkeypatch.setattr(settings, "reminder_days", "30,14,7,1")
    monkeypatch.setattr(settings, "smtp_host", None)

    session = Session(admin_engine, expire_on_commit=False)
    firm, _, _, _ = _seed_firm_with_deadline(
        session, "Firm D", [("itiraz", TODAY + timedelta(days=7), "pending")]
    )
    session.commit()
    session.close()

    from app.tasks import send_deadline_reminders
    send_deadline_reminders.func(str(firm.id))
    send_deadline_reminders.func(str(firm.id))  # second run

    session = Session(app_engine)
    session.execute(text("SELECT set_config('app.firm_id', :fid, true)"), {"fid": str(firm.id)})
    emails = session.query(Email).all()
    assert len(emails) == 1  # not 2 — deduplication worked
    session.close()


def test_overdue_reminder_on_day_minus_one(admin_engine, app_engine, monkeypatch):
    """A deadline 1 day overdue triggers an overdue reminder."""
    monkeypatch.setattr(settings, "reminder_days", "30,14,7,1")
    monkeypatch.setattr(settings, "smtp_host", None)

    session = Session(admin_engine, expire_on_commit=False)
    firm, _, _, _ = _seed_firm_with_deadline(
        session, "Firm E", [("cevap", TODAY - timedelta(days=1), "pending")]
    )
    session.commit()
    session.close()

    from app.tasks import send_deadline_reminders
    send_deadline_reminders.func(str(firm.id))

    session = Session(app_engine)
    session.execute(text("SELECT set_config('app.firm_id', :fid, true)"), {"fid": str(firm.id)})
    emails = session.query(Email).all()
    assert len(emails) == 1
    assert emails[0].template_key == "deadline_overdue"
    assert "GECİKMİŞ" in emails[0].subject
    session.close()


def test_overdue_weekly_escalation(admin_engine, app_engine, monkeypatch):
    """A deadline 7 days overdue triggers a weekly escalation reminder."""
    monkeypatch.setattr(settings, "reminder_days", "30,14,7,1")
    monkeypatch.setattr(settings, "smtp_host", None)

    session = Session(admin_engine, expire_on_commit=False)
    firm, _, _, _ = _seed_firm_with_deadline(
        session, "Firm F", [("cevap", TODAY - timedelta(days=7), "pending")]
    )
    session.commit()
    session.close()

    from app.tasks import send_deadline_reminders
    send_deadline_reminders.func(str(firm.id))

    session = Session(app_engine)
    session.execute(text("SELECT set_config('app.firm_id', :fid, true)"), {"fid": str(firm.id)})
    emails = session.query(Email).all()
    assert len(emails) == 1
    assert emails[0].template_key == "deadline_overdue"
    session.close()


def test_no_overdue_reminder_on_non_escalation_day(admin_engine, app_engine, monkeypatch):
    """A deadline 3 days overdue does NOT trigger a reminder (not -1, not weekly)."""
    monkeypatch.setattr(settings, "reminder_days", "30,14,7,1")
    monkeypatch.setattr(settings, "smtp_host", None)

    session = Session(admin_engine, expire_on_commit=False)
    firm, _, _, _ = _seed_firm_with_deadline(
        session, "Firm G", [("cevap", TODAY - timedelta(days=3), "pending")]
    )
    session.commit()
    session.close()

    from app.tasks import send_deadline_reminders
    send_deadline_reminders.func(str(firm.id))

    session = Session(app_engine)
    session.execute(text("SELECT set_config('app.firm_id', :fid, true)"), {"fid": str(firm.id)})
    emails = session.query(Email).all()
    assert len(emails) == 0
    session.close()


def test_reminders_scoped_to_firm(admin_engine, app_engine, monkeypatch):
    """Firm A's deadlines don't trigger reminders for firm B."""
    monkeypatch.setattr(settings, "reminder_days", "30,14,7,1")
    monkeypatch.setattr(settings, "smtp_host", None)

    session = Session(admin_engine, expire_on_commit=False)
    firm_a, _, _, _ = _seed_firm_with_deadline(
        session, "Firm H", [("itiraz", TODAY + timedelta(days=7), "pending")]
    )
    firm_b, _, _, _ = _seed_firm_with_deadline(
        session, "Firm I", [("cevap", TODAY + timedelta(days=14), "pending")]
    )
    session.commit()
    session.close()

    from app.tasks import send_deadline_reminders
    send_deadline_reminders.func(str(firm_a.id))

    # Firm A should have 1 email, Firm B should have 0.
    session = Session(app_engine)
    session.execute(text("SELECT set_config('app.firm_id', :fid, true)"), {"fid": str(firm_a.id)})
    a_emails = session.query(Email).all()
    assert len(a_emails) == 1

    session.execute(text("SELECT set_config('app.firm_id', :fid, true)"), {"fid": str(firm_b.id)})
    b_emails = session.query(Email).all()
    assert len(b_emails) == 0
    session.close()
