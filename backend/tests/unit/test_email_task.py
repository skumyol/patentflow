"""Unit tests for the email sending task (spec 020 / ADR-0009).

The SMTP connection is mocked — these tests verify the task's decision
logic (skip vs send vs fail) and the Email row state transitions, not
the SMTP protocol.
"""

from unittest.mock import AsyncMock, patch

import pytest

from app.core.settings import settings
from app.email import _smtp_send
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
