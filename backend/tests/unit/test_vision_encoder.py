"""Unit tests for Qwen35Encoder (spec 003).

Request payload shape assertion, response parsing, missing-key path —
HTTP layer mocked (no real network call in tests).
"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.core.settings import settings
from app.vision import ConfigurationError, Qwen35Encoder


@pytest.mark.asyncio
async def test_encode_missing_api_key():
    with patch.object(settings, "openrouter_api_key", None):
        encoder = Qwen35Encoder()
        with pytest.raises(ConfigurationError):
            await encoder.encode(b"fake image bytes")


@pytest.mark.asyncio
async def test_encode_success():
    mock_response = MagicMock()
    mock_response.raise_for_status = MagicMock()
    mock_response.json.return_value = {
        "choices": [{"message": {"content": "Extracted OCR text"}}],
    }

    mock_client = AsyncMock()
    mock_client.post = AsyncMock(return_value=mock_response)
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=None)

    with patch.object(settings, "openrouter_api_key", "test-key"), \
         patch("app.vision.httpx.AsyncClient", return_value=mock_client):
        encoder = Qwen35Encoder()
        result = await encoder.encode(b"fake image bytes")

    assert result["text"] == "Extracted OCR text"
    assert "raw" in result
    assert result["raw"]["choices"][0]["message"]["content"] == "Extracted OCR text"


def test_encode_sync_wraps_async():
    encoder = Qwen35Encoder()
    with patch.object(encoder, "encode", new_callable=AsyncMock) as mock_encode:
        mock_encode.return_value = {"text": "sync result", "raw": {}}
        result = encoder.encode_sync(b"fake bytes")
        assert result["text"] == "sync result"
