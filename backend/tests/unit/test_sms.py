"""Unit tests for the SMS sending pipeline (ADR-0016 / iletiMerkezi).

The iletiMerkezi API is mocked — these tests verify the task's decision
logic (skip vs send vs fail) and the SmsMessage row state transitions.
"""

import uuid
from unittest.mock import AsyncMock, MagicMock, patch

from app.core.settings import settings
from app.models import SmsMessage
from app.sms import _iletimerkezi_send, _resolve_sms_credentials


def test_resolve_credentials_returns_none_when_unconfigured(monkeypatch):
    """When no per-firm settings and no global env vars, returns None."""
    monkeypatch.setattr(settings, "sms_api_key", None)
    monkeypatch.setattr(settings, "sms_api_hash", None)
    monkeypatch.setattr(settings, "sms_sender_id", None)

    mock_db = MagicMock()
    mock_db.query.return_value.filter_by.return_value.first.return_value = None

    result = _resolve_sms_credentials(mock_db, uuid.uuid4())
    assert result is None


def test_resolve_credentials_falls_back_to_global(monkeypatch):
    """When no per-firm settings, falls back to global env vars."""
    monkeypatch.setattr(settings, "sms_api_key", "global_key")
    monkeypatch.setattr(settings, "sms_api_hash", "global_hash")
    monkeypatch.setattr(settings, "sms_sender_id", "GLOBAL")

    mock_db = MagicMock()
    mock_db.query.return_value.filter_by.return_value.first.return_value = None

    result = _resolve_sms_credentials(mock_db, uuid.uuid4())
    assert result == ("global_key", "global_hash", "GLOBAL")


def test_resolve_credentials_uses_per_firm_settings():
    """When per-firm settings exist, they take priority over global."""
    mock_db = MagicMock()
    mock_firm_sms = MagicMock()
    mock_firm_sms.api_key = "firm_key"
    mock_firm_sms.api_hash = "firm_hash"
    mock_firm_sms.sender_id = "FIRM"
    mock_db.query.return_value.filter_by.return_value.first.return_value = mock_firm_sms

    result = _resolve_sms_credentials(mock_db, uuid.uuid4())
    assert result == ("firm_key", "firm_hash", "FIRM")


def test_iletimerkezi_send_success():
    """When iletiMerkezi returns status 200, returns (message_id, None)."""
    sms = SmsMessage(
        to_phone="905551234567",
        body="Test SMS",
        template_key="deadline_reminder",
    )

    mock_response = MagicMock()
    mock_response.json.return_value = {
        "response": {
            "status": {"code": "200", "message": "OK"},
            "order": {"id": 12345},
        }
    }

    with patch("httpx.AsyncClient") as mock_client_class:
        mock_client = AsyncMock()
        mock_client.post = AsyncMock(return_value=mock_response)
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)
        mock_client_class.return_value = mock_client

        import asyncio
        message_id, error = asyncio.run(
            _iletimerkezi_send(sms, "key", "hash", "SENDER")
        )
        assert error is None
        assert message_id == "12345"


def test_iletimerkezi_send_failure():
    """When iletiMerkezi returns non-200, returns (None, error)."""
    sms = SmsMessage(
        to_phone="905551234567",
        body="Test SMS",
        template_key="deadline_reminder",
    )

    mock_response = MagicMock()
    mock_response.json.return_value = {
        "response": {
            "status": {"code": "401", "message": "Unauthorized"},
        }
    }

    with patch("httpx.AsyncClient") as mock_client_class:
        mock_client = AsyncMock()
        mock_client.post = AsyncMock(return_value=mock_response)
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)
        mock_client_class.return_value = mock_client

        import asyncio
        message_id, error = asyncio.run(
            _iletimerkezi_send(sms, "bad_key", "bad_hash", "SENDER")
        )
        assert message_id is None
        assert "401" in error
        assert "Unauthorized" in error


def test_iletimerkezi_send_network_error():
    """When the HTTP call raises, returns (None, error)."""
    sms = SmsMessage(
        to_phone="905551234567",
        body="Test SMS",
        template_key="deadline_reminder",
    )

    with patch("httpx.AsyncClient") as mock_client_class:
        mock_client = AsyncMock()
        mock_client.post = AsyncMock(side_effect=Exception("Connection refused"))
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)
        mock_client_class.return_value = mock_client

        import asyncio
        message_id, error = asyncio.run(
            _iletimerkezi_send(sms, "key", "hash", "SENDER")
        )
        assert message_id is None
        assert "Connection refused" in error
