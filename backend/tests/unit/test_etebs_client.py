"""Unit tests for the ETEBS Web Service client (spec 019).

Tests both endpoints against mocked httpx responses, covering:
- successful parsing of notifications and document parts
- error-code-to-exception mapping (all 6 codes from the technical doc)
- token-expired (code 002) raising the specific ETEBSTokenExpiredError
"""

import base64
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest

from app.etebs import (
    ETEBSClient,
    ETEBSError,
    ETEBSTokenExpiredError,
    _parse_etebs_date,
)

# Sample responses matching the technical document's examples.

_SAMPLE_NOTIFICATIONS = [
    {
        "EVRAK_NO": "2020-OE-123456",
        "DOSYA_NO": "2020/1234",
        "DOSYA_TURU": "MARKA",
        "UYGULAMAYA_KONMA_TARIHI": "2020-07-16T17:33:47.000Z",
        "BELGE_TARIHI": "2020-07-16T08:06:47.000Z",
        "BELGE_ACIKLAMASI": "Marka Başvurusu",
        "TEBLIG_TARIHI": "2020-07-17T09:00:23.000Z",
        "TEBELLUGEDEN": "MURAT DAYANAN",
    },
    {
        "EVRAK_NO": "2020-OE-789012",
        "DOSYA_NO": "2020/5678",
        "DOSYA_TURU": "TASARIM",
        "UYGULAMAYA_KONMA_TARIHI": "2020-07-16T17:33:47.000Z",
        "BELGE_TARIHI": "2020-07-16T08:06:47.000Z",
        "BELGE_ACIKLAMASI": "Karara İtiraz",
        "TEBLIG_TARIHI": "2020-07-17T09:00:23.000Z",
        "TEBELLUGEDEN": "MURAT DAYANAN",
    },
]

_SAMPLE_DOCUMENT_PARTS = [
    {
        "EVRAK_NO": "2020-OE-123456",
        "BELGE_ACIKLAMASI": "Marka Başvurusu",
        "BASE64": base64.b64encode(b"%PDF-1.4 fake pdf content").decode(),
    },
    {
        "EVRAK_NO": "2020-OE-123456",
        "BELGE_ACIKLAMASI": "Marka Başvurusu Ek-1",
        "BASE64": base64.b64encode(b"%PDF-1.4 fake attachment").decode(),
    },
]


def _mock_response(payload, status_code=200):
    """Create a mock httpx.Response with the given JSON payload."""
    resp = MagicMock(spec=httpx.Response)
    resp.status_code = status_code
    resp.json.return_value = payload
    resp.raise_for_status = MagicMock()
    return resp


class TestParseDate:
    def test_parse_z_suffix(self):
        dt = _parse_etebs_date("2020-07-16T17:33:47.000Z")
        assert dt.year == 2020
        assert dt.month == 7
        assert dt.day == 16
        assert dt.hour == 17
        assert dt.minute == 33
        assert dt.second == 47

    def test_parse_without_z(self):
        dt = _parse_etebs_date("2020-07-16T17:33:47.000+00:00")
        assert dt.year == 2020
        assert dt.hour == 17


class TestGetDailyNotifications:
    @pytest.mark.asyncio
    async def test_successful_parse(self):
        client = ETEBSClient("test-token", base_url="https://example.com")
        mock_resp = _mock_response(_SAMPLE_NOTIFICATIONS)
        client._client.post = AsyncMock(return_value=mock_resp)

        notifications = await client.get_daily_notifications()

        assert len(notifications) == 2
        n = notifications[0]
        assert n.evrak_no == "2020-OE-123456"
        assert n.dosya_no == "2020/1234"
        assert n.dosya_turu == "MARKA"
        assert n.belge_aciklamasi == "Marka Başvurusu"
        assert n.teblig_tarihi.year == 2020
        assert n.tebellugeden == "MURAT DAYANAN"

        n2 = notifications[1]
        assert n2.dosya_turu == "TASARIM"
        assert n2.belge_aciklamasi == "Karara İtiraz"

        await client.close()

    @pytest.mark.asyncio
    async def test_empty_mailbox(self):
        client = ETEBSClient("test-token", base_url="https://example.com")
        mock_resp = _mock_response([])
        client._client.post = AsyncMock(return_value=mock_resp)

        notifications = await client.get_daily_notifications()
        assert notifications == []
        await client.close()

    @pytest.mark.asyncio
    async def test_token_expired_raises_specific_error(self):
        client = ETEBSClient("expired-token", base_url="https://example.com")
        mock_resp = _mock_response({
            "IslemSonucKod": "002",
            "IslemSonucAck": "Gönderdiğiniz şifre hatalı veya daha önce kullanılmıştır.",
        })
        client._client.post = AsyncMock(return_value=mock_resp)

        with pytest.raises(ETEBSTokenExpiredError) as exc_info:
            await client.get_daily_notifications()

        assert exc_info.value.code == "002"
        await client.close()


class TestDownloadDocument:
    @pytest.mark.asyncio
    async def test_successful_parse(self):
        client = ETEBSClient("test-token", base_url="https://example.com")
        mock_resp = _mock_response(_SAMPLE_DOCUMENT_PARTS)
        client._client.post = AsyncMock(return_value=mock_resp)

        parts = await client.download_document("2020-OE-123456")

        assert len(parts) == 2
        assert parts[0].evrak_no == "2020-OE-123456"
        assert parts[0].belge_aciklamasi == "Marka Başvurusu"
        assert parts[1].belge_aciklamasi == "Marka Başvurusu Ek-1"
        # Verify base64 decodes to valid content
        decoded = base64.b64decode(parts[0].base64_content)
        assert decoded.startswith(b"%PDF")
        await client.close()

    @pytest.mark.asyncio
    async def test_single_part_response(self):
        """The API may return a single object instead of a list."""
        client = ETEBSClient("test-token", base_url="https://example.com")
        mock_resp = _mock_response(_SAMPLE_DOCUMENT_PARTS[0])
        client._client.post = AsyncMock(return_value=mock_resp)

        parts = await client.download_document("2020-OE-123456")
        assert len(parts) == 1
        await client.close()

    @pytest.mark.asyncio
    async def test_invalid_evrak_no(self):
        client = ETEBSClient("test-token", base_url="https://example.com")
        mock_resp = _mock_response({
            "IslemSonucKod": "004",
            "IslemSonucAck": "Hatalı Evrak Numarası",
        })
        client._client.post = AsyncMock(return_value=mock_resp)

        with pytest.raises(ETEBSError) as exc_info:
            await client.download_document("INVALID-NO")

        assert exc_info.value.code == "004"
        assert not isinstance(exc_info.value, ETEBSTokenExpiredError)
        await client.close()

    @pytest.mark.asyncio
    async def test_already_downloaded(self):
        client = ETEBSClient("test-token", base_url="https://example.com")
        mock_resp = _mock_response({
            "IslemSonucKod": "005",
            "IslemSonucAck": "Daha Önce İndirilmiş Evrak",
        })
        client._client.post = AsyncMock(return_value=mock_resp)

        with pytest.raises(ETEBSError) as exc_info:
            await client.download_document("2020-OE-123456")

        assert exc_info.value.code == "005"
        await client.close()

    @pytest.mark.asyncio
    async def test_no_attachment_found(self):
        client = ETEBSClient("test-token", base_url="https://example.com")
        mock_resp = _mock_response({
            "IslemSonucKod": "006",
            "IslemSonucAck": "Evraka Ait Ek Bulunamadı",
        })
        client._client.post = AsyncMock(return_value=mock_resp)

        with pytest.raises(ETEBSError) as exc_info:
            await client.download_document("2020-OE-123456")

        assert exc_info.value.code == "006"
        await client.close()


class TestErrorCodes:
    """Verify all 6 error codes from the technical document are handled."""

    @pytest.mark.asyncio
    @pytest.mark.parametrize("code,ack", [
        ("001", "Eksik Parametre"),
        ("002", "Hatalı Token"),
        ("003", "Sistem Hatası"),
        ("004", "Hatalı Evrak Numarası"),
        ("005", "Daha Önce İndirilmiş Evrak"),
        ("006", "Evraka Ait Ek Bulunamadı"),
    ])
    async def test_each_error_code(self, code, ack):
        client = ETEBSClient("test-token", base_url="https://example.com")
        mock_resp = _mock_response({
            "IslemSonucKod": code,
            "IslemSonucAck": ack,
        })
        client._client.post = AsyncMock(return_value=mock_resp)

        with pytest.raises(ETEBSError) as exc_info:
            await client.get_daily_notifications()

        assert exc_info.value.code == code
        if code == "002":
            assert isinstance(exc_info.value, ETEBSTokenExpiredError)
        await client.close()
