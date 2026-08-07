"""Outbound SMS sending pipeline (ADR-0016 / iletiMerkezi REST API).

`send_sms` creates an SmsMessage row (status=queued) and enqueues a
Procrastinate task. The task calls the iletiMerkezi REST API via httpx.

When `sms_api_key` is unset (and no per-firm SMS settings exist), the
task marks the SMS as `skipped` — same pattern as email with
`smtp_host=None`.

Per-firm SMS settings (ADR-0016): when a `firm_sms_settings` row exists
for the SMS's firm, those credentials are used instead of the global
env-var config.
"""

from __future__ import annotations

import logging
import uuid

from sqlalchemy.orm import Session

from app.audit import record_audit
from app.core.settings import settings
from app.models import FirmSmsSettings, SmsMessage

logger = logging.getLogger(__name__)

_ILETIMERKEZI_URL = "https://api.iletimerkezi.com/v1/send-sms/json"


def send_sms(
    db: Session,
    *,
    firm_id: uuid.UUID,
    to_phone: str,
    body: str,
    template_key: str,
    metadata: dict | None = None,
) -> SmsMessage:
    """Create an SmsMessage row (status=queued) and enqueue the send task.

    Returns the SmsMessage row with the id populated. The actual API
    call happens asynchronously in the Procrastinate task — this
    function only writes the row and defers the task.

    The caller is responsible for committing the transaction after this
    call (same pattern as `send_email`).
    """
    sms = SmsMessage(
        firm_id=firm_id,
        to_phone=to_phone,
        body=body,
        template_key=template_key,
        status="queued",
        metadata_=metadata or {},
    )
    db.add(sms)
    db.flush()

    from app.tasks import send_sms_task

    send_sms_task.defer(str(sms.id), str(firm_id))
    return sms


def _resolve_sms_credentials(db: Session, firm_id: uuid.UUID) -> tuple[str, str, str] | None:
    """Resolve SMS credentials for a firm.

    Checks per-firm settings first, falls back to global env vars.
    Returns (api_key, api_hash, sender_id) or None when unconfigured.
    """
    firm_sms = db.query(FirmSmsSettings).filter_by(firm_id=firm_id).first()
    if firm_sms is not None:
        return firm_sms.api_key, firm_sms.api_hash, firm_sms.sender_id

    if settings.sms_api_key and settings.sms_api_hash and settings.sms_sender_id:
        return settings.sms_api_key, settings.sms_api_hash, settings.sms_sender_id

    return None


async def _iletimerkezi_send(
    sms: SmsMessage, api_key: str, api_hash: str, sender_id: str
) -> tuple[str | None, str | None]:
    """Call the iletiMerkezi REST API to send one SMS.

    Returns (provider_message_id, error). On success, provider_message_id
    is the ID returned by iletiMerkezi and error is None. On failure,
    provider_message_id is None and error is the error string.
    """
    import httpx

    payload = {
        "request": {
            "authentication": {
                "key": api_key,
                "hash": api_hash,
            },
            "order": {
                "sender": sender_id,
                "message": {
                    "text": sms.body,
                    "receipents": {
                        "number": [sms.to_phone],
                    },
                },
                "iys": "0",
            },
        },
    }

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(_ILETIMERKEZI_URL, json=payload)
            data = resp.json()
    except Exception as exc:
        return None, str(exc)

    status_code = data.get("response", {}).get("status", {}).get("code", "")
    if status_code == "200":
        order_id = data.get("response", {}).get("order", {}).get("id")
        return str(order_id) if order_id else f"sent-{sms.id}", None

    error_msg = data.get("response", {}).get("status", {}).get("message", "Unknown error")
    return None, f"iletiMerkezi {status_code}: {error_msg}"


def _record_sms_audit(
    db: Session,
    *,
    firm_id: uuid.UUID,
    sms: SmsMessage,
    action: str,
) -> None:
    """Record an audit event for an SMS send/skip/fail."""
    record_audit(
        db,
        firm_id=firm_id,
        actor=None,
        action=action,
        target_type="sms",
        target_id=sms.id,
        metadata={
            "template_key": sms.template_key,
            "to_phone": sms.to_phone,
            "status": sms.status,
        },
    )
