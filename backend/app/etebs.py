"""ETEBS (Elektronik Tebligat) Web Service client.

Implements the two REST endpoints documented in the official TÜRKPATENT
ETEBS Web Servis Teknik Dokümanı (Version 1):

- Get Daily Notifications: lists tebliğ in the user's mailbox
- Get Download Document: downloads a specific tebliğ's PDF (base64)

The token is obtained manually from the ETEBS UI and is valid for 24
hours. This client does not automate token acquisition (e-Devlet login).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime

import httpx

logger = logging.getLogger(__name__)

# Error codes from the technical document (§3).
_ERROR_CODES: dict[str, str] = {
    "001": "Eksik Parametre",
    "002": "Hatalı Token",
    "003": "Sistem Hatası",
    "004": "Hatalı Evrak Numarası",
    "005": "Daha Önce İndirilmiş Evrak",
    "006": "Evraka Ait Ek Bulunamadı",
}

# ETEBS DOSYA_TURU → ip_type mapping (ADR-0008). Unknown values are
# lowercased and returned as-is — the ip_type column is a free string,
# not an enum, so new TÜRKPATENT categories don't need a code change.
DOSYA_TURU_MAP: dict[str, str] = {
    "PATENT": "patent",
    "MARKA": "trademark",
    "TASARIM": "design",
    "FAYDALI MODEL": "utility_model",
}


def map_dosya_turu(dosya_turu: str) -> str:
    """Map ETEBS DOSYA_TURU to ip_type. Unknown values are lowercased
    and returned as-is — the column is a free string."""
    return DOSYA_TURU_MAP.get(dosya_turu.upper(), dosya_turu.lower())


class ETEBSError(Exception):
    """Raised when the ETEBS API returns an error code (IslemSonucKod)."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(f"ETEBS error {code}: {message}")


class ETEBSTokenExpiredError(ETEBSError):
    """Raised specifically for code 002 — the token is invalid or expired.

    The caller should prompt the admin to obtain a fresh token from the
    ETEBS UI.
    """


@dataclass(frozen=True)
class ETEBSNotification:
    """One row from Get Daily Notifications."""

    evrak_no: str
    dosya_no: str
    dosya_turu: str
    uygulama_konma_tarihi: datetime
    belge_tarihi: datetime
    belge_aciklamasi: str
    ilgili_vekil: str
    teblig_tarihi: datetime
    tebellugeden: str


@dataclass(frozen=True)
class ETEBSDocumentPart:
    """One attachment from Get Download Document.

    A single evrak can have multiple parts (üst yazı + ekler). Each part
    is a base64-encoded PDF.
    """

    evrak_no: str
    belge_aciklamasi: str
    base64_content: str


def _parse_etebs_date(value: str) -> datetime:
    """Parse the ISO-8601 datetime format used by ETEBS
    (e.g. '2020-07-16T17:33:47.000Z')."""
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _check_error(payload: dict | list) -> None:
    """Inspect the response for an IslemSonucKod error field.

    The API returns error objects alongside (or instead of) data. The
    error shape is {'IslemSonucKod': '002', 'IslemSonucAck': '...'}.
    """
    if isinstance(payload, list):
        for item in payload:
            if isinstance(item, dict):
                _check_error(item)
        return

    if not isinstance(payload, dict):
        return

    code = payload.get("IslemSonucKod")
    if not code:
        return

    ack = payload.get("IslemSonucAck", _ERROR_CODES.get(code, "Bilinmeyen hata"))
    if code == "002":
        raise ETEBSTokenExpiredError(code, ack)
    raise ETEBSError(code, ack)


def _parse_notification(raw: dict) -> ETEBSNotification:
    return ETEBSNotification(
        evrak_no=raw["EVRAK_NO"],
        dosya_no=raw["DOSYA_NO"],
        dosya_turu=raw["DOSYA_TURU"],
        uygulama_konma_tarihi=_parse_etebs_date(raw["UYGULAMAYA_KONMA_TARIHI"]),
        belge_tarihi=_parse_etebs_date(raw["BELGE_TARIHI"]),
        belge_aciklamasi=raw.get("BELGE_ACIKLAMASI", ""),
        ilgili_vekil=raw.get("ILGILI_VEKIL", ""),
        teblig_tarihi=_parse_etebs_date(raw["TEBLIG_TARIHI"]),
        tebellugeden=raw.get("TEBELLUGEDEN", ""),
    )


def _parse_document_part(raw: dict) -> ETEBSDocumentPart:
    return ETEBSDocumentPart(
        evrak_no=raw["EVRAK_NO"],
        belge_aciklamasi=raw.get("BELGE_ACIKLAMASI", ""),
        base64_content=raw["BASE64"],
    )


class ETEBSClient:
    """Async client for the ETEBS Web Service.

    Usage::

        async with ETEBSClient(token, base_url=settings.etebs_base_url) as client:
            notifications = await client.get_daily_notifications()
            for notif in notifications:
                parts = await client.download_document(notif.evrak_no)
                ...
    """

    def __init__(
        self,
        token: str,
        *,
        base_url: str,
        timeout: float = 30.0,
    ) -> None:
        self._token = token
        self._client = httpx.AsyncClient(
            base_url=base_url,
            timeout=timeout,
            headers={"Content-Type": "application/json"},
        )

    async def get_daily_notifications(self) -> list[ETEBSNotification]:
        """POST /DAILY_NOTIFICATIONS?apikey=etebs — returns the day's
        tebliğ list from the mailbox."""
        resp = await self._client.post(
            "/DAILY_NOTIFICATIONS",
            params={"apikey": "etebs"},
            json={"TOKEN": self._token},
        )
        resp.raise_for_status()
        payload = resp.json()

        _check_error(payload)

        if not isinstance(payload, list):
            return []

        return [_parse_notification(item) for item in payload if isinstance(item, dict)]

    async def download_document(self, evrak_no: str) -> list[ETEBSDocumentPart]:
        """POST /DOWNLOAD_DOCUMENT?apikey=etebs — returns the PDF
        attachments for a specific evrak as base64 strings.

        Only one evrak per call (per the technical document). The evrak
        must be in the current daily notifications list.
        """
        resp = await self._client.post(
            "/DOWNLOAD_DOCUMENT",
            params={"apikey": "etebs"},
            json={"TOKEN": self._token, "DOCUMENT_NO": evrak_no},
        )
        resp.raise_for_status()
        payload = resp.json()

        _check_error(payload)

        # The response may be a list of parts or a single object.
        if isinstance(payload, dict):
            payload = [payload]
        if not isinstance(payload, list):
            return []

        return [_parse_document_part(item) for item in payload if isinstance(item, dict)]

    async def close(self) -> None:
        await self._client.aclose()

    async def __aenter__(self) -> ETEBSClient:
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.close()
