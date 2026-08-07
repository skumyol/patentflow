"""Outbound email sending pipeline (spec 020 / ADR-0009 / ADR-0015).

`send_email` creates an Email row (status=queued) and enqueues a
Procrastinate task. The task does the actual SMTP send via `aiosmtplib`.

When `smtp_host` is unset, the task marks the email as `skipped` —
development runs without an SMTP server, and the email log records what
would have been sent.

Per-firm SMTP settings (ADR-0015): when a `firm_smtp_settings` row exists
for the email's firm, the task uses those credentials instead of the
global env-var config. SMTP passwords are encrypted at rest with Fernet.
"""

from __future__ import annotations

import logging
import uuid
from email.message import EmailMessage
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from sqlalchemy.orm import Session

from app.audit import record_audit
from app.core.settings import settings
from app.models import Email, FirmSmtpSettings

logger = logging.getLogger(__name__)


def _get_fernet():
    """Return a Fernet instance for encrypting/decrypting SMTP passwords.

    Returns None when smtp_encryption_key is unset — per-firm SMTP
    settings cannot be saved without it.
    """
    if not settings.smtp_encryption_key:
        return None
    from cryptography.fernet import Fernet

    return Fernet(settings.smtp_encryption_key.encode())


def encrypt_smtp_password(password: str) -> str:
    """Encrypt an SMTP password with Fernet. Raises if no key is set."""
    f = _get_fernet()
    if f is None:
        raise ValueError("SMTP_ENCRYPTION_KEY is not set — cannot encrypt SMTP password")
    return f.encrypt(password.encode()).decode()


def decrypt_smtp_password(encrypted: str) -> str:
    """Decrypt an SMTP password with Fernet. Raises if no key is set."""
    f = _get_fernet()
    if f is None:
        raise ValueError("SMTP_ENCRYPTION_KEY is not set — cannot decrypt SMTP password")
    return f.decrypt(encrypted.encode()).decode()


def send_email(
    db: Session,
    *,
    firm_id: uuid.UUID,
    to_address: str,
    subject: str,
    body: str,
    template_key: str,
    metadata: dict | None = None,
    html_body: str | None = None,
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
        html_body=html_body,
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


async def _smtp_send(email: Email, db: Session | None = None) -> tuple[str | None, str | None]:
    """Connect to the SMTP server and send one message.

    Returns (message_id, error). On success, message_id is the SMTP
    server's response and error is None. On failure, message_id is None
    and error is the SMTP error string.

    When `smtp_host` is unset (and no per-firm settings exist), returns
    (None, None) — the caller treats this as 'skipped', not 'failed'.

    Per-firm SMTP settings (ADR-0015): when `db` is provided and a
    `firm_smtp_settings` row exists for the email's firm, those
    credentials are used instead of the global env-var config.
    """
    # Check for per-firm SMTP settings first (ADR-0015).
    host = settings.smtp_host
    port = settings.smtp_port
    username = settings.smtp_user
    password = settings.smtp_password
    from_addr = settings.smtp_from
    reply_to = settings.smtp_reply_to
    use_tls = settings.smtp_use_tls

    if db is not None:
        firm_smtp = db.query(FirmSmtpSettings).filter_by(firm_id=email.firm_id).first()
        if firm_smtp is not None:
            host = firm_smtp.smtp_host
            port = firm_smtp.smtp_port
            username = firm_smtp.smtp_user
            try:
                password = decrypt_smtp_password(firm_smtp.smtp_password)
            except Exception as exc:
                logger.error("Failed to decrypt SMTP password for firm %s: %s", email.firm_id, exc)
                return None, f"SMTP password decryption failed: {exc}"
            from_addr = firm_smtp.smtp_from
            reply_to = firm_smtp.smtp_reply_to
            use_tls = firm_smtp.smtp_use_tls

    if not host:
        logger.warning("SMTP host not configured — email %s skipped", email.id)
        return None, None

    from email.utils import formatdate

    import aiosmtplib

    if email.html_body:
        msg = MIMEMultipart("alternative")
        msg["From"] = from_addr
        msg["To"] = email.to_address
        msg["Subject"] = email.subject
        if reply_to:
            msg["Reply-To"] = reply_to
        msg["Date"] = formatdate(localtime=True)
        msg.attach(MIMEText(email.body, "plain", "utf-8"))
        msg.attach(MIMEText(email.html_body, "html", "utf-8"))
    else:
        msg = EmailMessage()
        msg["From"] = from_addr
        msg["To"] = email.to_address
        msg["Subject"] = email.subject
        if reply_to:
            msg["Reply-To"] = reply_to
        msg["Date"] = formatdate(localtime=True)
        msg.set_content(email.body)

    try:
        await aiosmtplib.send(
            msg,
            hostname=host,
            port=port,
            username=username,
            password=password,
            start_tls=use_tls,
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
