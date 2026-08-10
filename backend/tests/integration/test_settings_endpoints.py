"""Per-firm SMTP/SMS settings endpoints (spec 037 / ADR-0015 / ADR-0016).

Integration tests for PUT/GET/DELETE /settings/smtp and /settings/sms.
Covers: password encryption on save, 500 when SMTP_ENCRYPTION_KEY is
unset, credentials never returned in GET, CRUD lifecycle, staff-only
access, and cross-firm isolation at the endpoint level.

RLS scoping of the underlying tables is already covered by
test_email_isolation.py — these tests focus on endpoint behavior.
"""

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.settings import settings
from app.email import decrypt_smtp_password
from app.models import Firm, FirmSmtpSettings, FirmSmsSettings, User
from app.security import hash_password
from tests.conftest import requires_disposable_db
from tests.integration.conftest import auth_headers, seed_firm

pytestmark = requires_disposable_db

_TEST_FERNET_KEY = Fernet.generate_key().decode()

_SMTP_PAYLOAD = {
    "smtp_host": "smtp.test.com",
    "smtp_port": 587,
    "smtp_user": "user@test.com",
    "smtp_password": "test-password",
    "smtp_from": "noreply@test.com",
    "smtp_reply_to": None,
    "smtp_use_tls": True,
}

_SMS_PAYLOAD = {
    "api_key": "test-api-key",
    "api_hash": "test-api-hash",
    "sender_id": "TESTSNDR",
}


def _seed_firm_with_client(admin_engine, firm_name, client_email):
    """Create a firm with both a staff and a client user in one session.

    Avoids the flaky FK violation that happens when seed_client_user
    opens a separate session from seed_firm — the Procrastinate listener
    can interfere between the two transactions.
    """
    session = Session(admin_engine, expire_on_commit=False)
    firm = Firm(name=firm_name)
    session.add(firm)
    session.flush()
    staff = User(
        firm_id=firm.id,
        email=f"staff@{firm_name.lower().replace(' ', '')}.com",
        password_hash=hash_password("test123456"),
    )
    client = User(
        firm_id=firm.id,
        email=client_email,
        password_hash=hash_password("test123456"),
        role="client",
    )
    session.add_all([staff, client])
    session.commit()
    session.close()
    return firm, staff, client


@pytest.fixture(autouse=True)
def _ensure_encryption_key(monkeypatch):
    """Provide a Fernet key for tests that exercise the SMTP happy path.

    Tests that need the key unset monkeypatch it to None themselves
    after this fixture runs. Restored automatically by monkeypatch.
    """
    monkeypatch.setattr(settings, "smtp_encryption_key", _TEST_FERNET_KEY)


# ---------------------------------------------------------------------------
# SMTP endpoints
# ---------------------------------------------------------------------------


class TestSmtpSettings:
    def test_put_stores_encrypted_password(self, client, admin_engine):
        firm, staff = seed_firm(admin_engine, "SMTP Firm")
        resp = client.put(
            "/settings/smtp",
            headers=auth_headers(staff, firm),
            json=_SMTP_PAYLOAD,
        )
        assert resp.status_code == 200
        assert resp.json() == {"smtp_configured": True}

        # The stored password is not plaintext — it's a Fernet token.
        with admin_engine.connect() as conn:
            row = conn.execute(
                text(
                    "SELECT smtp_password, smtp_host FROM firm_smtp_settings "
                    "WHERE firm_id = :fid"
                ),
                {"fid": str(firm.id)},
            ).first()
        assert row is not None
        assert row.smtp_password != "test-password"
        assert decrypt_smtp_password(row.smtp_password) == "test-password"
        assert row.smtp_host == "smtp.test.com"

    def test_put_500_when_encryption_key_unset(self, client, admin_engine, monkeypatch):
        monkeypatch.setattr(settings, "smtp_encryption_key", None)
        firm, staff = seed_firm(admin_engine, "No Key Firm")
        resp = client.put(
            "/settings/smtp",
            headers=auth_headers(staff, firm),
            json=_SMTP_PAYLOAD,
        )
        assert resp.status_code == 500
        assert "SMTP_ENCRYPTION_KEY" in resp.json()["detail"]

    def test_get_returns_only_boolean(self, client, admin_engine):
        firm, staff = seed_firm(admin_engine, "Get SMTP Firm")
        client.put(
            "/settings/smtp",
            headers=auth_headers(staff, firm),
            json=_SMTP_PAYLOAD,
        )
        resp = client.get("/settings/smtp", headers=auth_headers(staff, firm))
        assert resp.status_code == 200
        body = resp.json()
        assert body == {"smtp_configured": True}
        # No credential fields in the response.
        for key in ("smtp_password", "smtp_user", "smtp_host", "smtp_port"):
            assert key not in body

    def test_get_false_when_not_configured(self, client, admin_engine):
        firm, staff = seed_firm(admin_engine, "Fresh SMTP Firm")
        resp = client.get("/settings/smtp", headers=auth_headers(staff, firm))
        assert resp.status_code == 200
        assert resp.json() == {"smtp_configured": False}

    def test_delete_reverts_to_unconfigured(self, client, admin_engine):
        firm, staff = seed_firm(admin_engine, "Delete SMTP Firm")
        client.put(
            "/settings/smtp",
            headers=auth_headers(staff, firm),
            json=_SMTP_PAYLOAD,
        )
        resp = client.delete("/settings/smtp", headers=auth_headers(staff, firm))
        assert resp.status_code == 200
        assert resp.json() == {"smtp_configured": False}

        # Row is gone from the DB.
        with admin_engine.connect() as conn:
            row = conn.execute(
                text(
                    "SELECT 1 FROM firm_smtp_settings WHERE firm_id = :fid"
                ),
                {"fid": str(firm.id)},
            ).first()
        assert row is None

        # GET confirms.
        resp = client.get("/settings/smtp", headers=auth_headers(staff, firm))
        assert resp.json() == {"smtp_configured": False}

    def test_put_updates_existing_row(self, client, admin_engine):
        firm, staff = seed_firm(admin_engine, "Update SMTP Firm")
        client.put(
            "/settings/smtp",
            headers=auth_headers(staff, firm),
            json=_SMTP_PAYLOAD,
        )
        # Second PUT with a different host.
        updated = {**_SMTP_PAYLOAD, "smtp_host": "smtp.newhost.com"}
        resp = client.put(
            "/settings/smtp",
            headers=auth_headers(staff, firm),
            json=updated,
        )
        assert resp.status_code == 200
        assert resp.json() == {"smtp_configured": True}

        # Only one row, with the new host.
        with admin_engine.connect() as conn:
            rows = conn.execute(
                text(
                    "SELECT smtp_host FROM firm_smtp_settings WHERE firm_id = :fid"
                ),
                {"fid": str(firm.id)},
            ).fetchall()
        assert len(rows) == 1
        assert rows[0].smtp_host == "smtp.newhost.com"

    def test_endpoints_require_staff(self, client, admin_engine):
        firm, _, client_user = _seed_firm_with_client(
            admin_engine, "Staff Gate SMTP Firm", "client@smtpgate.com"
        )
        headers = auth_headers(client_user, firm)

        assert client.put("/settings/smtp", headers=headers, json=_SMTP_PAYLOAD).status_code == 403
        assert client.get("/settings/smtp", headers=headers).status_code == 403
        assert client.delete("/settings/smtp", headers=headers).status_code == 403


# ---------------------------------------------------------------------------
# SMS endpoints
# ---------------------------------------------------------------------------


class TestSmsSettings:
    def test_put_stores_credentials(self, client, admin_engine):
        firm, staff = seed_firm(admin_engine, "SMS Firm")
        resp = client.put(
            "/settings/sms",
            headers=auth_headers(staff, firm),
            json=_SMS_PAYLOAD,
        )
        assert resp.status_code == 200
        assert resp.json() == {"sms_configured": True}

        with admin_engine.connect() as conn:
            row = conn.execute(
                text(
                    "SELECT api_key, api_hash, sender_id FROM firm_sms_settings "
                    "WHERE firm_id = :fid"
                ),
                {"fid": str(firm.id)},
            ).first()
        assert row is not None
        assert row.api_key == "test-api-key"
        assert row.api_hash == "test-api-hash"
        assert row.sender_id == "TESTSNDR"

    def test_get_returns_only_boolean(self, client, admin_engine):
        firm, staff = seed_firm(admin_engine, "Get SMS Firm")
        client.put(
            "/settings/sms",
            headers=auth_headers(staff, firm),
            json=_SMS_PAYLOAD,
        )
        resp = client.get("/settings/sms", headers=auth_headers(staff, firm))
        assert resp.status_code == 200
        body = resp.json()
        assert body == {"sms_configured": True}
        for key in ("api_key", "api_hash", "sender_id"):
            assert key not in body

    def test_get_false_when_not_configured(self, client, admin_engine):
        firm, staff = seed_firm(admin_engine, "Fresh SMS Firm")
        resp = client.get("/settings/sms", headers=auth_headers(staff, firm))
        assert resp.status_code == 200
        assert resp.json() == {"sms_configured": False}

    def test_delete_reverts_to_unconfigured(self, client, admin_engine):
        firm, staff = seed_firm(admin_engine, "Delete SMS Firm")
        client.put(
            "/settings/sms",
            headers=auth_headers(staff, firm),
            json=_SMS_PAYLOAD,
        )
        resp = client.delete("/settings/sms", headers=auth_headers(staff, firm))
        assert resp.status_code == 200
        assert resp.json() == {"sms_configured": False}

        with admin_engine.connect() as conn:
            row = conn.execute(
                text("SELECT 1 FROM firm_sms_settings WHERE firm_id = :fid"),
                {"fid": str(firm.id)},
            ).first()
        assert row is None

    def test_put_updates_existing_row(self, client, admin_engine):
        firm, staff = seed_firm(admin_engine, "Update SMS Firm")
        client.put(
            "/settings/sms",
            headers=auth_headers(staff, firm),
            json=_SMS_PAYLOAD,
        )
        updated = {**_SMS_PAYLOAD, "sender_id": "NEWSENDR"}
        resp = client.put(
            "/settings/sms",
            headers=auth_headers(staff, firm),
            json=updated,
        )
        assert resp.status_code == 200
        assert resp.json() == {"sms_configured": True}

        with admin_engine.connect() as conn:
            rows = conn.execute(
                text(
                    "SELECT sender_id FROM firm_sms_settings WHERE firm_id = :fid"
                ),
                {"fid": str(firm.id)},
            ).fetchall()
        assert len(rows) == 1
        assert rows[0].sender_id == "NEWSENDR"

    def test_endpoints_require_staff(self, client, admin_engine):
        firm, _, client_user = _seed_firm_with_client(
            admin_engine, "Staff Gate SMS Firm", "client@smsgate.com"
        )
        headers = auth_headers(client_user, firm)

        assert client.put("/settings/sms", headers=headers, json=_SMS_PAYLOAD).status_code == 403
        assert client.get("/settings/sms", headers=headers).status_code == 403
        assert client.delete("/settings/sms", headers=headers).status_code == 403


# ---------------------------------------------------------------------------
# Cross-firm isolation (endpoint level)
# ---------------------------------------------------------------------------


class TestCrossFirmIsolation:
    def test_firm_a_cannot_see_firm_b_smtp_settings(self, client, admin_engine):
        firm_a, staff_a = seed_firm(admin_engine, "Firm A SMTP")
        firm_b, staff_b = seed_firm(admin_engine, "Firm B SMTP")

        # Firm A configures SMTP.
        client.put(
            "/settings/smtp",
            headers=auth_headers(staff_a, firm_a),
            json=_SMTP_PAYLOAD,
        )
        # Firm B sees nothing.
        resp = client.get("/settings/smtp", headers=auth_headers(staff_b, firm_b))
        assert resp.status_code == 200
        assert resp.json() == {"smtp_configured": False}


# ---------------------------------------------------------------------------
# Reminder cadence endpoints (spec 038)
# ---------------------------------------------------------------------------


class TestReminderSettings:
    def test_get_returns_global_default_on_fresh_firm(self, client, admin_engine):
        firm, staff = seed_firm(admin_engine, "Reminder Fresh Firm")
        resp = client.get("/settings/reminders", headers=auth_headers(staff, firm))
        assert resp.status_code == 200
        body = resp.json()
        assert body["source"] == "global_default"
        assert body["reminder_days"] == [30, 14, 7, 1]
        assert body["sms_reminder_levels"] == [7, 1]

    def test_put_stores_per_firm_cadence(self, client, admin_engine):
        firm, staff = seed_firm(admin_engine, "Reminder Put Firm")
        resp = client.put(
            "/settings/reminders",
            headers=auth_headers(staff, firm),
            json={"reminder_days": [60, 30, 14, 7, 1], "sms_reminder_levels": [7, 1]},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["source"] == "per_firm"
        assert body["reminder_days"] == [60, 30, 14, 7, 1]
        assert body["sms_reminder_levels"] == [7, 1]

        # Stored in the firms table.
        with admin_engine.connect() as conn:
            row = conn.execute(
                text("SELECT reminder_days, sms_reminder_levels FROM firms WHERE id = :fid"),
                {"fid": str(firm.id)},
            ).first()
        assert row.reminder_days == "60,30,14,7,1"
        assert row.sms_reminder_levels == "7,1"

    def test_put_rejects_sms_level_not_in_reminder_days(self, client, admin_engine):
        firm, staff = seed_firm(admin_engine, "Reminder Invalid SMS Firm")
        resp = client.put(
            "/settings/reminders",
            headers=auth_headers(staff, firm),
            json={"reminder_days": [30, 14, 7, 1], "sms_reminder_levels": [14, 5]},
        )
        assert resp.status_code == 400
        assert "5" in resp.json()["detail"]

    def test_put_rejects_empty_reminder_days(self, client, admin_engine):
        firm, staff = seed_firm(admin_engine, "Reminder Empty Days Firm")
        resp = client.put(
            "/settings/reminders",
            headers=auth_headers(staff, firm),
            json={"reminder_days": [], "sms_reminder_levels": []},
        )
        assert resp.status_code == 400

    def test_delete_reverts_to_global_default(self, client, admin_engine):
        firm, staff = seed_firm(admin_engine, "Reminder Delete Firm")
        client.put(
            "/settings/reminders",
            headers=auth_headers(staff, firm),
            json={"reminder_days": [60, 30, 7, 1], "sms_reminder_levels": [7, 1]},
        )
        resp = client.delete("/settings/reminders", headers=auth_headers(staff, firm))
        assert resp.status_code == 200
        body = resp.json()
        assert body["source"] == "global_default"
        assert body["reminder_days"] == [30, 14, 7, 1]

        # Columns are NULL.
        with admin_engine.connect() as conn:
            row = conn.execute(
                text("SELECT reminder_days FROM firms WHERE id = :fid"),
                {"fid": str(firm.id)},
            ).first()
        assert row.reminder_days is None

    def test_endpoints_require_staff(self, client, admin_engine):
        firm, _, client_user = _seed_firm_with_client(
            admin_engine, "Reminder Staff Gate Firm", "client@remindergate.com"
        )
        headers = auth_headers(client_user, firm)

        assert client.get("/settings/reminders", headers=headers).status_code == 403
        assert client.put(
            "/settings/reminders",
            headers=headers,
            json={"reminder_days": [30, 7, 1], "sms_reminder_levels": [7]},
        ).status_code == 403
        assert client.delete("/settings/reminders", headers=headers).status_code == 403
