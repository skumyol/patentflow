import asyncio
import logging
import uuid
from datetime import UTC, datetime

from app.core.procrastinate import procrastinate_app
from app.email import _record_email_audit, _smtp_send
from app.models import Email, SmsMessage
from app.sms import _iletimerkezi_send, _record_sms_audit, _resolve_sms_credentials
from app.tasks.shared import _SET_FIRM_ID

logger = logging.getLogger(__name__)


# --- Outbound email (spec 020 / ADR-0009) ---


@procrastinate_app.task(name="app.tasks.send_email_task", queue="email", retry=2)
def send_email_task(email_id: str, firm_id: str) -> None:
    """Load an Email row, connect to SMTP, send, update status.

    On 4xx SMTP response: re-raise for Procrastinate retry (up to 2).
    On 5xx SMTP response: mark as failed, do not retry.
    On missing smtp_host: mark as skipped, log warning.

    Sets `app.firm_id` for RLS before loading the Email row (ADR-0004).
    """
    import app.tasks

    db = app.tasks._get_worker_session(uuid.UUID(firm_id))
    try:
        email = db.get_one(Email, uuid.UUID(email_id))
        if email.status != "queued":
            logger.warning(
                "Email %s is not queued (status=%s) — skipping", email_id, email.status
            )
            return

        message_id, error = asyncio.run(_smtp_send(email, db))

        if error is None and message_id is None:
            # smtp_host not configured — skip, not fail.
            email.status = "skipped"
            _record_email_audit(
                db, firm_id=uuid.UUID(firm_id), email=email, action="email.skip"
            )
        elif error is None:
            email.status = "sent"
            email.smtp_message_id = message_id
            email.sent_at = datetime.now(UTC)
            _record_email_audit(
                db, firm_id=uuid.UUID(firm_id), email=email, action="email.send"
            )
        else:
            # Check if it's a permanent (5xx) or transient (4xx) failure.
            # aiosmtplib.SMTPResponseException was caught in _smtp_send and
            # stringified as "SMTP {code}: {message}". Parse the code.
            is_permanent = error.startswith("SMTP 5")
            email.smtp_error = error
            if is_permanent:
                email.status = "failed"
                _record_email_audit(
                    db, firm_id=uuid.UUID(firm_id), email=email, action="email.fail"
                )
            else:
                # Transient — let Procrastinate retry by re-raising.
                db.rollback()
                raise Exception(error)

        db.commit()
    except Exception:
        db.rollback()
        db.execute(_SET_FIRM_ID, {"fid": str(firm_id)})
        email = db.get_one(Email, email_id)
        email.status = "failed"
        db.commit()
        raise
    finally:
        db.close()


# --- Outbound SMS (ADR-0016 / iletiMerkezi) ---


@procrastinate_app.task(name="app.tasks.send_sms_task", queue="email", retry=2)
def send_sms_task(sms_id: str, firm_id: str) -> None:
    """Load an SmsMessage row, call iletiMerkezi API, update status.

    On success: status='sent', provider_message_id set.
    On failure: status='failed', provider_error set.
    On missing SMS config: status='skipped'.

    Sets `app.firm_id` for RLS before loading the SmsMessage row (ADR-0004).
    """
    import app.tasks

    db = app.tasks._get_worker_session(uuid.UUID(firm_id))
    try:
        sms = db.get_one(SmsMessage, uuid.UUID(sms_id))
        if sms.status != "queued":
            logger.warning(
                "SMS %s is not queued (status=%s) — skipping", sms_id, sms.status
            )
            return

        creds = _resolve_sms_credentials(db, uuid.UUID(firm_id))
        if creds is None:
            sms.status = "skipped"
            _record_sms_audit(
                db, firm_id=uuid.UUID(firm_id), sms=sms, action="sms.skip"
            )
            db.commit()
            return

        api_key, api_hash, sender_id = creds
        message_id, error = asyncio.run(
            _iletimerkezi_send(sms, api_key, api_hash, sender_id)
        )

        if error is None:
            sms.status = "sent"
            sms.provider_message_id = message_id
            sms.sent_at = datetime.now(UTC)
            _record_sms_audit(
                db, firm_id=uuid.UUID(firm_id), sms=sms, action="sms.send"
            )
        else:
            sms.provider_error = error
            sms.status = "failed"
            _record_sms_audit(
                db, firm_id=uuid.UUID(firm_id), sms=sms, action="sms.fail"
            )

        db.commit()
    except Exception:
        db.rollback()
        db.execute(_SET_FIRM_ID, {"fid": str(firm_id)})
        sms = db.get_one(SmsMessage, sms_id)
        sms.status = "failed"
        db.commit()
        raise
    finally:
        db.close()
