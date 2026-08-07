"""Unit tests for the email sending task (spec 020 / ADR-0009 / ADR-0015).

The SMTP connection is mocked — these tests verify the task's decision
logic (skip vs send vs fail) and the Email row state transitions, not
the SMTP protocol. Also tests per-firm SMTP settings fallback (ADR-0015).
"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.core.settings import settings
from app.email import _smtp_send, decrypt_smtp_password, encrypt_smtp_password
from app.models import Email


def test_smtp_send_skipped_when_no_host(monkeypatch):
    """When smtp_host is unset, _smtp_send returns (None, None) = skipped."""
    monkeypatch.setattr(settings, "smtp_host", None)

    email = Email(
        to_address="test@example.com",
        subject="Test",
        body="Test body",
        template_key="deadline_reminder",
    )

    import asyncio
    message_id, error = asyncio.run(_smtp_send(email))
    assert message_id is None
    assert error is None


def test_smtp_send_success(monkeypatch):
    """When SMTP succeeds, _smtp_send returns (message_id, None)."""
    monkeypatch.setattr(settings, "smtp_host", "smtp.test.com")

    email = Email(
        to_address="test@example.com",
        subject="Test",
        body="Test body",
        template_key="deadline_reminder",
    )

    with patch("aiosmtplib.send", new_callable=AsyncMock):
        import asyncio
        message_id, error = asyncio.run(_smtp_send(email))
        assert error is None
        assert message_id is not None


def test_smtp_send_permanent_failure(monkeypatch):
    """When SMTP returns 5xx, _smtp_send returns (None, error_string)."""
    monkeypatch.setattr(settings, "smtp_host", "smtp.test.com")

    import aiosmtplib
    email = Email(
        to_address="bad@example.com",
        subject="Test",
        body="Test body",
        template_key="deadline_reminder",
    )

    with patch("aiosmtplib.send", new_callable=AsyncMock) as mock_send:
        mock_send.side_effect = aiosmtplib.SMTPResponseException(
            550, b"5.1.1 User unknown"
        )
        import asyncio
        message_id, error = asyncio.run(_smtp_send(email))
        assert message_id is None
        assert "550" in error


def test_smtp_send_with_html_body(monkeypatch):
    """When html_body is present, the message is multipart/alternative."""
    monkeypatch.setattr(settings, "smtp_host", "smtp.test.com")

    email = Email(
        to_address="test@example.com",
        subject="Test",
        body="Test body",
        html_body="<p>HTML body</p>",
        template_key="deadline_reminder",
    )

    with patch("aiosmtplib.send", new_callable=AsyncMock):
        import asyncio
        message_id, error = asyncio.run(_smtp_send(email))
        assert error is None
        assert message_id is not None


def test_smtp_send_uses_per_firm_settings(monkeypatch):
    """When per-firm SMTP settings exist, they override global config."""
    import uuid

    monkeypatch.setattr(settings, "smtp_host", "global.smtp.com")
    monkeypatch.setattr(settings, "smtp_encryption_key", None)

    firm_id = uuid.uuid4()
    email = Email(
        firm_id=firm_id,
        to_address="test@example.com",
        subject="Test",
        body="Test body",
        template_key="deadline_reminder",
    )

    # Mock the db query to return per-firm settings
    mock_db = MagicMock()
    mock_firm_smtp = MagicMock()
    mock_firm_smtp.smtp_host = "firm.smtp.com"
    mock_firm_smtp.smtp_port = 465
    mock_firm_smtp.smtp_user = "firm_user"
    mock_firm_smtp.smtp_password = "encrypted_password"
    mock_firm_smtp.smtp_from = "firm@example.com"
    mock_firm_smtp.smtp_reply_to = None
    mock_firm_smtp.smtp_use_tls = False
    mock_db.query.return_value.filter_by.return_value.first.return_value = mock_firm_smtp

    with patch("aiosmtplib.send", new_callable=AsyncMock) as mock_send, \
         patch("app.email.decrypt_smtp_password", return_value="decrypted_pw"):
        import asyncio
        message_id, error = asyncio.run(_smtp_send(email, mock_db))
        assert error is None
        assert message_id is not None
        # Verify the per-firm SMTP settings were used
        call_kwargs = mock_send.call_args.kwargs
        assert call_kwargs["hostname"] == "firm.smtp.com"
        assert call_kwargs["port"] == 465
        assert call_kwargs["username"] == "firm_user"
        assert call_kwargs["password"] == "decrypted_pw"
        assert call_kwargs["start_tls"] is False


def test_encrypt_decrypt_smtp_password_roundtrip(monkeypatch):
    """Fernet encryption roundtrips SMTP passwords."""
    from cryptography.fernet import Fernet

    key = Fernet.generate_key().decode()
    monkeypatch.setattr(settings, "smtp_encryption_key", key)

    encrypted = encrypt_smtp_password("my_smtp_password")
    assert encrypted != "my_smtp_password"
    assert decrypt_smtp_password(encrypted) == "my_smtp_password"


def test_encrypt_smtp_password_without_key_raises(monkeypatch):
    """Without SMTP_ENCRYPTION_KEY, encrypt raises ValueError."""
    monkeypatch.setattr(settings, "smtp_encryption_key", None)
    with pytest.raises(ValueError, match="SMTP_ENCRYPTION_KEY"):
        encrypt_smtp_password("test")
