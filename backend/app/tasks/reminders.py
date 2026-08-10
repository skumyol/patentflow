import logging
import uuid
from datetime import UTC, datetime

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.database import engine
from app.core.procrastinate import procrastinate_app
from app.email import send_email
from app.email_templates import render_template
from app.models import Firm
from app.reminders import (
    _sms_already_sent,
    build_reminder_context,
    find_deadlines_for_reminder,
    get_recipient_addresses,
    get_recipient_phones,
    get_reminder_days,
    get_sms_reminder_levels,
)
from app.sms import send_sms

logger = logging.getLogger(__name__)


# --- Deadline reminder engine (spec 021) ---


@procrastinate_app.task(name="app.tasks.send_deadline_reminders", queue="email", retry=1)
def send_deadline_reminders(firm_id: str | None = None) -> None:
    """Daily reminder scan. If firm_id is None, runs for all firms.
    If firm_id is provided, runs for that firm only.

    For each firm:
    1. Set app.firm_id for RLS.
    2. Query deadlines needing reminders today.
    3. For each candidate: render template, call send_email for each
       recipient, record reminder level in emails.metadata.
    4. Send SMS for levels in sms_reminder_levels and overdue deadlines
       (ADR-0016).
    5. Update deadline.reminder_sent = True after the first reminder.
    """
    import app.tasks

    firm_ids = _get_all_firm_ids() if firm_id is None else [uuid.UUID(firm_id)]
    today = datetime.now(UTC).date()

    for fid in firm_ids:
        db = app.tasks._get_worker_session(fid)
        try:
            # Per-firm reminder cadence (spec 038): read the firm's columns,
            # falling back to global env vars when NULL.
            firm = db.get_one(Firm, fid)
            reminder_days = get_reminder_days(firm)
            sms_levels = get_sms_reminder_levels(firm)
            candidates = find_deadlines_for_reminder(db, today, reminder_days)
            if not candidates:
                continue

            recipients = get_recipient_addresses(db, fid)
            if not recipients:
                logger.warning("No recipients for firm %s — skipping reminders", fid)
                continue

            phones = get_recipient_phones(db, fid)

            sent_count = 0
            for candidate in candidates:
                template_key = (
                    "deadline_overdue" if candidate.is_overdue else "deadline_reminder"
                )
                context = build_reminder_context(candidate)
                subject, body, html_body = render_template(template_key, **context)

                for recipient in recipients:
                    send_email(
                        db,
                        firm_id=fid,
                        to_address=recipient,
                        subject=subject,
                        body=body,
                        html_body=html_body,
                        template_key=template_key,
                        metadata={
                            "deadline_id": str(candidate.deadline.id),
                            "reminder_level": candidate.reminder_level,
                            "days_until_due": candidate.days_until_due,
                            "file_id": str(candidate.file.id),
                            "application_no": candidate.file.application_no,
                        },
                    )

                # SMS: send for levels in sms_reminder_levels and for
                # overdue deadlines (ADR-0016).
                should_send_sms = (
                    (candidate.is_overdue or candidate.reminder_level in sms_levels)
                    and phones
                    and not _sms_already_sent(
                        db, candidate.deadline.id, candidate.reminder_level
                    )
                )

                if should_send_sms:
                    sms_body = (
                        f"{candidate.file.application_no} - {candidate.deadline.deadline_type} "
                        f"surei {candidate.deadline.due_date.isoformat()}"
                    )
                    if candidate.is_overdue:
                        sms_body += f" (GECIKTI {-candidate.days_until_due} gun)"
                    else:
                        sms_body += f" ({candidate.days_until_due} gun kaldi)"

                    for phone in phones:
                        send_sms(
                            db,
                            firm_id=fid,
                            to_phone=phone,
                            body=sms_body,
                            template_key=template_key,
                            metadata={
                                "deadline_id": str(candidate.deadline.id),
                                "reminder_level": candidate.reminder_level,
                                "days_until_due": candidate.days_until_due,
                                "file_id": str(candidate.file.id),
                                "application_no": candidate.file.application_no,
                            },
                        )

                # Mark the deadline as having had a reminder sent.
                candidate.deadline.reminder_sent = True

                # Record a deadline.reminder audit event.
                app.tasks.record_audit(
                    db,
                    firm_id=fid,
                    actor=None,
                    action="deadline.reminder",
                    target_type="deadline",
                    target_id=candidate.deadline.id,
                    metadata={
                        "reminder_level": candidate.reminder_level,
                        "days_until_due": candidate.days_until_due,
                    },
                )

                # Zero-miss escalation audit trail (spec 028): record a
                # distinct deadline.escalated event for overdue deadlines,
                # deduplicated by deadline_id + reminder_level.
                if candidate.is_overdue and not _escalation_already_recorded(
                    db, candidate.deadline.id, candidate.reminder_level
                ):
                    app.tasks.record_audit(
                        db,
                        firm_id=fid,
                        actor=None,
                        action="deadline.escalated",
                        target_type="deadline",
                        target_id=candidate.deadline.id,
                        metadata={
                            "reminder_level": candidate.reminder_level,
                            "days_until_due": candidate.days_until_due,
                            "deadline_type": candidate.deadline.deadline_type,
                            "application_no": candidate.file.application_no,
                        },
                    )

                sent_count += 1

            db.commit()
            logger.info("Sent %d reminder(s) for firm %s", sent_count, fid)
        except Exception:
            db.rollback()
            logger.exception("Reminder scan failed for firm %s", fid)
            raise
        finally:
            db.close()


def _get_all_firm_ids() -> list[uuid.UUID]:
    """Get all firm IDs for the daily scan. Uses a fresh session without
    RLS (firms table is not tenant-scoped)."""
    db = Session(engine)
    try:
        rows = db.query(Firm.id).all()
        return [r[0] for r in rows]
    finally:
        db.close()


def _escalation_already_recorded(
    db: Session, deadline_id: uuid.UUID, reminder_level: int
) -> bool:
    """Check whether a deadline.escalated audit event already exists for
    this deadline at this reminder level (spec 028 deduplication).

    Prevents duplicate escalation events on task retries.
    """
    result = db.execute(
        text(
            "SELECT 1 FROM audit_events "
            "WHERE action = 'deadline.escalated' "
            "AND target_id = :deadline_id "
            "AND metadata->>'reminder_level' = :reminder_level "
            "LIMIT 1"
        ),
        {
            "deadline_id": str(deadline_id),
            "reminder_level": str(reminder_level),
        },
    )
    return result.first() is not None
