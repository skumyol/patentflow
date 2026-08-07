"""Email and SMS table RLS isolation (spec 020 / ADR-0015 / ADR-0016).

Verifies that the emails, firm_smtp_settings, sms_messages, and
firm_sms_settings tables are firm-scoped at the database level —
firm A cannot see firm B's rows. Same pattern as
test_tenant_isolation.py: RLS-under-test queries go through the restricted
app role (settings.database_url), seeding goes through the superuser
role (settings.migration_database_url).
"""

import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.core.settings import settings
from app.models import Email, Firm, FirmSmsSettings, FirmSmtpSettings, SmsMessage, User
from app.security import hash_password
from tests.conftest import wipe_all, requires_disposable_db

pytestmark = requires_disposable_db


@pytest.fixture
def admin_engine():
    return create_engine(settings.migration_database_url, pool_pre_ping=True)


@pytest.fixture
def app_engine():
    # RLS-under-test queries go through the restricted app role — this is
    # the whole point: if the test connected as the superuser, RLS would
    # silently not apply and the test would prove nothing (ADR-0004).
    return create_engine(settings.database_url, pool_pre_ping=True)


@pytest.fixture(autouse=True)
def _clean_db(admin_engine):
    wipe_all(admin_engine)
    yield
    wipe_all(admin_engine)
def _seed_firm_with_email(session, firm_name, email_address, subject):
    firm = Firm(name=firm_name)
    session.add(firm)
    session.flush()

    user = User(
        firm_id=firm.id,
        email=f"admin@{firm_name.lower().replace(' ', '')}.com",
        password_hash=hash_password("test123456"),
    )
    session.add(user)

    email = Email(
        id=uuid.uuid4(),
        firm_id=firm.id,
        to_address=email_address,
        subject=subject,
        body="Test body",
        template_key="deadline_reminder",
        status="sent",
        sent_at=datetime.now(UTC),
    )
    session.add(email)
    return firm, user, email


def test_email_rows_are_firm_scoped(admin_engine, app_engine):
    """Firm A's email rows are invisible to firm B at the DB level."""
    session = Session(admin_engine, expire_on_commit=False)
    firm_a, _, _ = _seed_firm_with_email(
        session, "Firm A", "a@test.com", "Firm A reminder"
    )
    firm_b, _, _ = _seed_firm_with_email(
        session, "Firm B", "b@test.com", "Firm B reminder"
    )
    session.commit()
    session.close()

    # Query as firm A through the restricted app role — should see only
    # firm A's email.
    session = Session(app_engine)
    session.execute(text("SELECT set_config('app.firm_id', :fid, true)"), {"fid": str(firm_a.id)})
    rows = session.query(Email).all()
    assert len(rows) == 1
    assert rows[0].subject == "Firm A reminder"
    session.close()

    # Query as firm B — should see only firm B's email.
    session = Session(app_engine)
    session.execute(text("SELECT set_config('app.firm_id', :fid, true)"), {"fid": str(firm_b.id)})
    rows = session.query(Email).all()
    assert len(rows) == 1
    assert rows[0].subject == "Firm B reminder"
    session.close()


def test_no_firm_id_sees_no_emails(admin_engine, app_engine):
    """Without app.firm_id set, no email rows are visible (RLS denies all)."""
    session = Session(admin_engine, expire_on_commit=False)
    _seed_firm_with_email(session, "Firm C", "c@test.com", "Firm C reminder")
    session.commit()
    session.close()

    # Query through the restricted app role without setting app.firm_id —
    # RLS should deny all rows.
    session = Session(app_engine)
    rows = session.query(Email).all()
    assert len(rows) == 0
    session.close()


def _seed_firm_with_smtp_settings(session, firm_name):
    """Seed a firm with per-firm SMTP settings (ADR-0015)."""
    firm = Firm(name=firm_name)
    session.add(firm)
    session.flush()

    user = User(
        firm_id=firm.id,
        email=f"admin@{firm_name.lower().replace(' ', '')}.com",
        password_hash=hash_password("test123456"),
    )
    session.add(user)

    smtp = FirmSmtpSettings(
        id=uuid.uuid4(),
        firm_id=firm.id,
        smtp_host=f"smtp.{firm_name.lower().replace(' ', '')}.com",
        smtp_port=587,
        smtp_user="user",
        smtp_password="encrypted_token",
        smtp_from=f"noreply@{firm_name.lower().replace(' ', '')}.com",
    )
    session.add(smtp)
    return firm, user, smtp


def test_firm_smtp_settings_are_firm_scoped(admin_engine, app_engine):
    """Firm A's SMTP settings are invisible to firm B (ADR-0015)."""
    session = Session(admin_engine, expire_on_commit=False)
    firm_a, _, _ = _seed_firm_with_smtp_settings(session, "Firm A")
    firm_b, _, _ = _seed_firm_with_smtp_settings(session, "Firm B")
    session.commit()
    session.close()

    # Query as firm A — should see only firm A's SMTP settings.
    session = Session(app_engine)
    session.execute(text("SELECT set_config('app.firm_id', :fid, true)"), {"fid": str(firm_a.id)})
    rows = session.query(FirmSmtpSettings).all()
    assert len(rows) == 1
    assert "firma" in rows[0].smtp_host
    session.close()

    # Query as firm B — should see only firm B's SMTP settings.
    session = Session(app_engine)
    session.execute(text("SELECT set_config('app.firm_id', :fid, true)"), {"fid": str(firm_b.id)})
    rows = session.query(FirmSmtpSettings).all()
    assert len(rows) == 1
    assert "firmb" in rows[0].smtp_host
    session.close()


def _seed_firm_with_sms(session, firm_name, phone, body):
    """Seed a firm with an SMS message and SMS settings (ADR-0016)."""
    firm = Firm(name=firm_name)
    session.add(firm)
    session.flush()

    user = User(
        firm_id=firm.id,
        email=f"admin@{firm_name.lower().replace(' ', '')}.com",
        password_hash=hash_password("test123456"),
        phone=phone,
    )
    session.add(user)

    sms = SmsMessage(
        id=uuid.uuid4(),
        firm_id=firm.id,
        to_phone=phone,
        body=body,
        template_key="deadline_reminder",
        status="sent",
        sent_at=datetime.now(UTC),
    )
    session.add(sms)

    sms_settings = FirmSmsSettings(
        id=uuid.uuid4(),
        firm_id=firm.id,
        api_key=f"key_{firm_name}",
        api_hash=f"hash_{firm_name}",
        sender_id="FIRM",
    )
    session.add(sms_settings)
    return firm, user, sms


def test_sms_messages_are_firm_scoped(admin_engine, app_engine):
    """Firm A's SMS messages are invisible to firm B (ADR-0016)."""
    session = Session(admin_engine, expire_on_commit=False)
    firm_a, _, _ = _seed_firm_with_sms(session, "Firm A", "90555111", "Firm A SMS")
    firm_b, _, _ = _seed_firm_with_sms(session, "Firm B", "90555222", "Firm B SMS")
    session.commit()
    session.close()

    # Query as firm A — should see only firm A's SMS messages.
    session = Session(app_engine)
    session.execute(text("SELECT set_config('app.firm_id', :fid, true)"), {"fid": str(firm_a.id)})
    rows = session.query(SmsMessage).all()
    assert len(rows) == 1
    assert rows[0].body == "Firm A SMS"
    session.close()

    # Query as firm B — should see only firm B's SMS messages.
    session = Session(app_engine)
    session.execute(text("SELECT set_config('app.firm_id', :fid, true)"), {"fid": str(firm_b.id)})
    rows = session.query(SmsMessage).all()
    assert len(rows) == 1
    assert rows[0].body == "Firm B SMS"
    session.close()


def test_firm_sms_settings_are_firm_scoped(admin_engine, app_engine):
    """Firm A's SMS settings are invisible to firm B (ADR-0016)."""
    session = Session(admin_engine, expire_on_commit=False)
    firm_a, _, _ = _seed_firm_with_sms(session, "Firm A", "90555111", "Firm A SMS")
    firm_b, _, _ = _seed_firm_with_sms(session, "Firm B", "90555222", "Firm B SMS")
    session.commit()
    session.close()

    # Query as firm A — should see only firm A's SMS settings.
    session = Session(app_engine)
    session.execute(text("SELECT set_config('app.firm_id', :fid, true)"), {"fid": str(firm_a.id)})
    rows = session.query(FirmSmsSettings).all()
    assert len(rows) == 1
    assert rows[0].api_key == "key_Firm A"
    session.close()

    # Query as firm B — should see only firm B's SMS settings.
    session = Session(app_engine)
    session.execute(text("SELECT set_config('app.firm_id', :fid, true)"), {"fid": str(firm_b.id)})
    rows = session.query(FirmSmsSettings).all()
    assert len(rows) == 1
    assert rows[0].api_key == "key_Firm B"
    session.close()

