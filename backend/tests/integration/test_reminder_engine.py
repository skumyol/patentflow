"""Integration tests for the deadline reminder engine (spec 021).

Tests the full task path: RLS-scoped query, deduplication via email log,
reminder_sent flag, and audit event recording. Uses a disposable Postgres
— same pattern as test_review_queue.py.
"""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.core.settings import settings
from app.models import AuditEvent, Deadline, Email, Firm, PatentFile, SmsMessage, User
from app.security import hash_password
from tests.conftest import requires_disposable_db, wipe_all

pytestmark = requires_disposable_db

# The app computes "today" server-side (datetime.now(UTC).date()), so the
# tests must anchor to the real current date — a hardcoded date goes stale
# the day after it's written and every seeded deadline silently shifts.
TODAY = datetime.now(UTC).date()




@pytest.fixture
def app_engine():
    # RLS-under-test queries go through the restricted app role — same
    # pattern as test_tenant_isolation.py.
    return create_engine(settings.database_url, pool_pre_ping=True)


@pytest.fixture(autouse=True)
def _mock_procrastinate_defer(monkeypatch):
    """The Procrastinate app isn't opened in tests, so .defer() would
    raise AppNotOpen. Patch it to a no-op — the Email/SMS row is still
    created (that happens before defer), which is what the tests verify."""
    from app.tasks import send_email_task, send_sms_task
    monkeypatch.setattr(send_email_task, "defer", lambda *a, **kw: None)
    monkeypatch.setattr(send_sms_task, "defer", lambda *a, **kw: None)


@pytest.fixture(autouse=True)
def _clean_db(admin_engine):
    wipe_all(admin_engine)
    yield
    wipe_all(admin_engine)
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
    monkeypatch.setattr(settings, "smtp_host", None)
    monkeypatch.setattr(settings, "sms_api_key", None)  # skip actual SMTP
    monkeypatch.setattr(settings, "sms_api_key", None)  # skip actual SMS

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
    monkeypatch.setattr(settings, "sms_api_key", None)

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
    monkeypatch.setattr(settings, "sms_api_key", None)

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
    """If an email was already sent for this deadline+level, no duplicate."""
    monkeypatch.setattr(settings, "reminder_days", "30,14,7,1")
    monkeypatch.setattr(settings, "smtp_host", None)
    monkeypatch.setattr(settings, "sms_api_key", None)

    session = Session(admin_engine, expire_on_commit=False)
    firm, _, file, [deadline_id] = _seed_firm_with_deadline(
        session, "Firm D", [("itiraz", TODAY + timedelta(days=7), "pending")]
    )
    # Manually seed an email row simulating a previous 7-day reminder.
    existing_email = Email(
        id=uuid.uuid4(),
        firm_id=firm.id,
        to_address="staff@firmd.com",
        subject="itiraz süresi yaklaşıyor — 2024/D0001",
        body="Test body",
        template_key="deadline_reminder",
        status="sent",
        metadata_={
            "deadline_id": str(deadline_id),
            "reminder_level": 7,
            "days_until_due": 7,
            "file_id": str(file.id),
            "application_no": file.application_no,
        },
    )
    session.add(existing_email)
    session.commit()
    session.close()

    # Run the reminder task — should find the existing email and skip.
    from app.tasks import send_deadline_reminders
    send_deadline_reminders.func(str(firm.id))

    session = Session(app_engine)
    session.execute(text("SELECT set_config('app.firm_id', :fid, true)"), {"fid": str(firm.id)})
    emails = session.query(Email).all()
    assert len(emails) == 1  # only the manually seeded one — no duplicate
    session.close()


def test_overdue_reminder_on_day_minus_one(admin_engine, app_engine, monkeypatch):
    """A deadline 1 day overdue triggers an overdue reminder."""
    monkeypatch.setattr(settings, "reminder_days", "30,14,7,1")
    monkeypatch.setattr(settings, "smtp_host", None)
    monkeypatch.setattr(settings, "sms_api_key", None)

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
    monkeypatch.setattr(settings, "sms_api_key", None)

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
    monkeypatch.setattr(settings, "sms_api_key", None)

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
    monkeypatch.setattr(settings, "sms_api_key", None)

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


def test_sms_sent_for_7_day_reminder_with_phone(admin_engine, app_engine, monkeypatch):
    """A 7-day deadline with a staff user who has a phone triggers SMS (ADR-0016)."""
    monkeypatch.setattr(settings, "reminder_days", "30,14,7,1")
    monkeypatch.setattr(settings, "sms_reminder_levels", "7,1")
    monkeypatch.setattr(settings, "smtp_host", None)
    monkeypatch.setattr(settings, "sms_api_key", None)  # SMS will be queued but skipped at send

    session = Session(admin_engine, expire_on_commit=False)
    firm, user, file, [deadline_id] = _seed_firm_with_deadline(
        session, "Firm J", [("itiraz", TODAY + timedelta(days=7), "pending")]
    )
    # Give the staff user a phone number
    user.phone = "905551234567"
    session.commit()
    session.close()

    from app.tasks import send_deadline_reminders
    send_deadline_reminders.func(str(firm.id))

    session = Session(app_engine)
    session.execute(text("SELECT set_config('app.firm_id', :fid, true)"), {"fid": str(firm.id)})
    emails = session.query(Email).all()
    assert len(emails) == 1  # email reminder always fires
    sms_messages = session.query(SmsMessage).all()
    assert len(sms_messages) == 1  # SMS fires for 7-day level
    assert sms_messages[0].template_key == "deadline_reminder"
    assert "7" in sms_messages[0].body or "kaldi" in sms_messages[0].body
    session.close()


def test_no_sms_for_30_day_reminder(admin_engine, app_engine, monkeypatch):
    """A 30-day deadline does NOT trigger SMS (only 7,1 by default)."""
    monkeypatch.setattr(settings, "reminder_days", "30,14,7,1")
    monkeypatch.setattr(settings, "sms_reminder_levels", "7,1")
    monkeypatch.setattr(settings, "smtp_host", None)
    monkeypatch.setattr(settings, "sms_api_key", None)

    session = Session(admin_engine, expire_on_commit=False)
    firm, user, file, [deadline_id] = _seed_firm_with_deadline(
        session, "Firm K", [("itiraz", TODAY + timedelta(days=30), "pending")]
    )
    user.phone = "905551234567"
    session.commit()
    session.close()

    from app.tasks import send_deadline_reminders
    send_deadline_reminders.func(str(firm.id))

    session = Session(app_engine)
    session.execute(text("SELECT set_config('app.firm_id', :fid, true)"), {"fid": str(firm.id)})
    emails = session.query(Email).all()
    assert len(emails) == 1  # email fires for 30-day
    sms_messages = session.query(SmsMessage).all()
    assert len(sms_messages) == 0  # no SMS for 30-day level
    session.close()


def test_sms_sent_for_overdue_deadline(admin_engine, app_engine, monkeypatch):
    """An overdue deadline triggers SMS regardless of sms_reminder_levels."""
    monkeypatch.setattr(settings, "reminder_days", "30,14,7,1")
    monkeypatch.setattr(settings, "sms_reminder_levels", "7,1")
    monkeypatch.setattr(settings, "smtp_host", None)
    monkeypatch.setattr(settings, "sms_api_key", None)

    session = Session(admin_engine, expire_on_commit=False)
    firm, user, file, [deadline_id] = _seed_firm_with_deadline(
        session, "Firm L", [("cevap", TODAY - timedelta(days=1), "pending")]
    )
    user.phone = "905551234567"
    session.commit()
    session.close()

    from app.tasks import send_deadline_reminders
    send_deadline_reminders.func(str(firm.id))

    session = Session(app_engine)
    session.execute(text("SELECT set_config('app.firm_id', :fid, true)"), {"fid": str(firm.id)})
    sms_messages = session.query(SmsMessage).all()
    assert len(sms_messages) == 1
    assert sms_messages[0].template_key == "deadline_overdue"
    assert "GECIKTI" in sms_messages[0].body
    session.close()


def test_no_sms_without_phone(admin_engine, app_engine, monkeypatch):
    """No SMS is sent when no staff user has a phone number."""
    monkeypatch.setattr(settings, "reminder_days", "30,14,7,1")
    monkeypatch.setattr(settings, "sms_reminder_levels", "7,1")
    monkeypatch.setattr(settings, "smtp_host", None)
    monkeypatch.setattr(settings, "sms_api_key", None)

    session = Session(admin_engine, expire_on_commit=False)
    firm, user, file, [deadline_id] = _seed_firm_with_deadline(
        session, "Firm M", [("itiraz", TODAY + timedelta(days=7), "pending")]
    )
    # user.phone is not set — no SMS should be sent
    session.commit()
    session.close()

    from app.tasks import send_deadline_reminders
    send_deadline_reminders.func(str(firm.id))

    session = Session(app_engine)
    session.execute(text("SELECT set_config('app.firm_id', :fid, true)"), {"fid": str(firm.id)})
    emails = session.query(Email).all()
    assert len(emails) == 1  # email still fires
    sms_messages = session.query(SmsMessage).all()
    assert len(sms_messages) == 0  # no SMS without phone
    session.close()


def test_escalation_audit_for_overdue_deadline(admin_engine, app_engine, monkeypatch):
    """An overdue deadline records a deadline.escalated audit event (spec 028)."""
    monkeypatch.setattr(settings, "reminder_days", "30,14,7,1")
    monkeypatch.setattr(settings, "smtp_host", None)
    monkeypatch.setattr(settings, "sms_api_key", None)

    session = Session(admin_engine, expire_on_commit=False)
    firm, _, file, [deadline_id] = _seed_firm_with_deadline(
        session, "Firm N", [("cevap", TODAY - timedelta(days=1), "pending")]
    )
    session.commit()
    session.close()

    from app.tasks import send_deadline_reminders
    send_deadline_reminders.func(str(firm.id))

    session = Session(app_engine)
    session.execute(text("SELECT set_config('app.firm_id', :fid, true)"), {"fid": str(firm.id)})
    escalations = session.query(AuditEvent).filter_by(action="deadline.escalated").all()
    assert len(escalations) == 1
    assert escalations[0].target_id == deadline_id
    assert escalations[0].payload["days_until_due"] == -1
    assert escalations[0].payload["deadline_type"] == "cevap"
    assert escalations[0].payload["application_no"] == file.application_no
    session.close()


def test_no_escalation_audit_for_non_overdue(admin_engine, app_engine, monkeypatch):
    """A non-overdue deadline does NOT get a deadline.escalated event."""
    monkeypatch.setattr(settings, "reminder_days", "30,14,7,1")
    monkeypatch.setattr(settings, "smtp_host", None)
    monkeypatch.setattr(settings, "sms_api_key", None)

    session = Session(admin_engine, expire_on_commit=False)
    firm, _, _, _ = _seed_firm_with_deadline(
        session, "Firm O", [("itiraz", TODAY + timedelta(days=7), "pending")]
    )
    session.commit()
    session.close()

    from app.tasks import send_deadline_reminders
    send_deadline_reminders.func(str(firm.id))

    session = Session(app_engine)
    session.execute(text("SELECT set_config('app.firm_id', :fid, true)"), {"fid": str(firm.id)})
    escalations = session.query(AuditEvent).filter_by(action="deadline.escalated").all()
    assert len(escalations) == 0
    # But the regular reminder audit should exist.
    reminders = session.query(AuditEvent).filter_by(action="deadline.reminder").all()
    assert len(reminders) == 1
    session.close()


def test_escalation_deduplication_on_retry(admin_engine, app_engine, monkeypatch):
    """Running the task twice for the same overdue deadline produces only
    one deadline.escalated audit event (spec 028 deduplication)."""
    monkeypatch.setattr(settings, "reminder_days", "30,14,7,1")
    monkeypatch.setattr(settings, "smtp_host", None)
    monkeypatch.setattr(settings, "sms_api_key", None)

    session = Session(admin_engine, expire_on_commit=False)
    firm, _, _, _ = _seed_firm_with_deadline(
        session, "Firm P", [("cevap", TODAY - timedelta(days=1), "pending")]
    )
    session.commit()
    session.close()

    from app.tasks import send_deadline_reminders
    send_deadline_reminders.func(str(firm.id))
    # Run again — deduplication should prevent a second escalation event.
    send_deadline_reminders.func(str(firm.id))

    session = Session(app_engine)
    session.execute(text("SELECT set_config('app.firm_id', :fid, true)"), {"fid": str(firm.id)})
    escalations = session.query(AuditEvent).filter_by(action="deadline.escalated").all()
    assert len(escalations) == 1
    session.close()
