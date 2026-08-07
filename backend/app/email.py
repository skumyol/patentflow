"""Outbound email sending pipeline (spec 020 / ADR-0009).

`send_email` creates an Email row (status=queued) and enqueues a
Procrastinate task. The task does the actual SMTP send via `aiosmtplib`.

When `smtp_host` is unset, the task marks the email as `skipped` —
development runs without an SMTP server, and the email log records what
would have been sent.
"""

from __future__ import annotations

import logging
import uuid
from email.message import EmailMessage

from sqlalchemy.orm import Session

from app.audit import record_audit
from app.core.settings import settings
from app.models import Email

logger = logging.getLogger(__name__)


def send_email(
    db: Session,
    *,
    firm_id: uuid.UUID,
    to_address: str,
    subject: str,
    body: str,
    template_key: str,
    metadata: dict | None = None,
) -> Email:
    """Create an Email row (status=queued) and enqueue the send task.

    Returns the Email row with the id populated. The actual SMTP send
    happens asynchronously in the Procrastinate task — this function
    only writes the row and defers the task.

    The caller is responsible for committing the transaction after this
    call (same pattern as `record_audit`).
    """
    email = Email(
        firm_id=firm_id,
        to_address=to_address,
        subject=subject,
        body=body,
        template_key=template_key,
        status="queued",
        metadata_=metadata or {},
    )
    db.add(email)
    db.flush()  # populate email.id before deferring the task

    # Import here to avoid a circular dependency at module load time —
    # tasks.py imports from this module's callers, and this module's
    # task reference points back to tasks.py.
    from app.tasks import send_email_task

    send_email_task.defer(str(email.id), str(firm_id))
    return email


async def _smtp_send(email: Email) -> tuple[str | None, str | None]:
    """Connect to the SMTP server and send one message.

    Returns (message_id, error). On success, message_id is the SMTP
    server's response and error is None. On failure, message_id is None
    and error is the SMTP error string.

    When `smtp_host` is unset, returns (None, None) — the caller treats
    this as 'skipped', not 'failed'.
    """
    if not settings.smtp_host:
        logger.warning("SMTP host not configured — email %s skipped", email.id)
        return None, None

    import aiosmtplib
    from email.utils import formatdate

    msg = EmailMessage()
    msg["From"] = settings.smtp_from
    msg["To"] = email.to_address
    msg["Subject"] = email.subject
    if settings.smtp_reply_to:
        msg["Reply-To"] = settings.smtp_reply_to
    msg["Date"] = formatdate(localtime=True)
    msg.set_content(email.body)

    try:
        await aiosmtplib.send(
            msg,
            hostname=settings.smtp_host,
            port=settings.smtp_port,
            username=settings.smtp_user,
            password=settings.smtp_password,
            start_tls=settings.smtp_use_tls,
        )
    except aiosmtplib.SMTPResponseException as exc:
        # 5xx = permanent failure, 4xx = transient (Procrastinate retries)
        return None, f"SMTP {exc.code}: {exc.message}"
    except Exception as exc:
        return None, str(exc)

    # aiosmtplib.send doesn't return the message_id directly; we log a
    # placeholder. The SMTP server's acceptance is the success signal.
    return f"sent-{email.id}", None


def _record_email_audit(
    db: Session,
    *,
    firm_id: uuid.UUID,
    email: Email,
    action: str,
) -> None:
    """Record an audit event for an email send/skip/fail."""
    record_audit(
        db,
        firm_id=firm_id,
        actor=None,
        action=action,
        target_type="email",
        target_id=email.id,
        metadata={
            "template_key": email.template_key,
            "to_address": email.to_address,
            "status": email.status,
        },
    )
