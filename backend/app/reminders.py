"""Deadline reminder engine (spec 021).

A daily Procrastinate task scans for deadlines approaching their due date
and sends reminder emails via the spec 020 email pipeline. Overdue
deadlines get an escalation reminder on day -1 and every 7 days
thereafter.

Deduplication: before sending, the task checks whether an email with
matching `deadline_id` and `reminder_level` already exists in the
`emails` table. This prevents duplicate reminders for the same level.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime

from sqlalchemy import cast, String, text as sql_text
from sqlalchemy.orm import Session

from app.core.settings import settings
from app.email import send_email
from app.email_templates import render_template
from app.models import Deadline, Email, Firm, PatentFile, User

logger = logging.getLogger(__name__)


@dataclass
class ReminderCandidate:
    deadline: Deadline
    file: PatentFile
    days_until_due: int       # negative for overdue
    reminder_level: int       # the matching reminder_days value (positive)
    is_overdue: bool


def get_reminder_days(firm: Firm | None = None) -> list[int]:
    """Parse reminder days from the firm's column, falling back to
    settings.reminder_days when the column is NULL or firm is None.

    E.g. "30,14,7,1" → [30, 14, 7, 1]. Handles whitespace and single
    values. Invalid entries are silently dropped (a typo in env vars
    shouldn't crash the daily task).
    """
    raw = firm.reminder_days if firm and firm.reminder_days else settings.reminder_days
    days: list[int] = []
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue
        try:
            days.append(int(part))
        except ValueError:
            logger.warning("Invalid reminder_days entry: %r — skipping", part)
    return sorted(days, reverse=True)


def find_deadlines_for_reminder(
    db: Session, today: date, reminder_days: list[int]
) -> list[ReminderCandidate]:
    """Query deadlines that need a reminder today.

    A deadline needs a reminder when:
    - status = 'pending' (not needs_review, not completed, not cancelled)
    - days_until_due matches one of reminder_days (exact match), OR
    - days_until_due < 0 and it's day -1 or a weekly escalation
    - no email has been sent for this deadline at this reminder level
      (checked via emails.metadata)
    """
    candidates: list[ReminderCandidate] = []

    # Query all pending deadlines with their files. RLS scopes this to
    # the current firm (the task sets app.firm_id before calling).
    rows = (
        db.query(Deadline, PatentFile)
        .join(PatentFile, Deadline.file_id == PatentFile.id)
        .filter(Deadline.status == "pending")
        .all()
    )

    for deadline, file in rows:
        days_until_due = (deadline.due_date - today).days

        # Determine the reminder level for this deadline today.
        reminder_level = _match_reminder_level(days_until_due, reminder_days)
        if reminder_level is None:
            continue

        # Check deduplication: has an email already been sent for this
        # deadline at this reminder level?
        if _reminder_already_sent(db, deadline.id, reminder_level):
            continue

        candidates.append(
            ReminderCandidate(
                deadline=deadline,
                file=file,
                days_until_due=days_until_due,
                reminder_level=reminder_level,
                is_overdue=days_until_due < 0,
            )
        )

    return candidates


def _match_reminder_level(days_until_due: int, reminder_days: list[int]) -> int | None:
    """Determine which reminder level fires today for this deadline.

    - Positive days_until_due: exact match against reminder_days.
    - days_until_due == -1: first overdue reminder (level = -1).
    - days_until_due < -1 and (-days_until_due) % 7 == 0: weekly
      escalation (level = -days_until_due, the number of days overdue).
    - Otherwise: None (no reminder today).
    """
    if days_until_due >= 0:
        if days_until_due in reminder_days:
            return days_until_due
        return None

    # Overdue: day -1 is the first overdue reminder.
    if days_until_due == -1:
        return -1

    # Weekly escalation: every 7 days after the due date.
    days_overdue = -days_until_due
    if days_overdue % 7 == 0:
        return days_overdue

    return None


def _reminder_already_sent(db: Session, deadline_id: uuid.UUID, reminder_level: int) -> bool:
    """Check whether a reminder email has already been sent for this
    deadline at this reminder level.

    Queries the emails table's metadata JSONB for matching deadline_id
    and reminder_level. RLS scopes this to the current firm.
    """
    # Use a raw SQL query for the JSONB containment check — SQLAlchemy's
    # JSONB operators vary by version, and this is a simple ->> extraction.
    result = db.execute(
        sql_text(
            "SELECT 1 FROM emails "
            "WHERE metadata->>'deadline_id' = :deadline_id "
            "AND metadata->>'reminder_level' = :reminder_level "
            "AND status IN ('sent', 'skipped', 'queued') "
            "LIMIT 1"
        ),
        {
            "deadline_id": str(deadline_id),
            "reminder_level": str(reminder_level),
        },
    )
    return result.first() is not None


def build_reminder_context(candidate: ReminderCandidate) -> dict:
    """Build the template kwargs for the deadline_reminder or
    deadline_overdue template."""
    if candidate.is_overdue:
        return {
            "deadline_type": candidate.deadline.deadline_type,
            "application_no": candidate.file.application_no,
            "due_date": candidate.deadline.due_date.isoformat(),
            "days_overdue": -candidate.days_until_due,
            "description": candidate.deadline.description or "—",
        }
    return {
        "deadline_type": candidate.deadline.deadline_type,
        "application_no": candidate.file.application_no,
        "due_date": candidate.deadline.due_date.isoformat(),
        "days_until_due": candidate.days_until_due,
        "description": candidate.deadline.description or "—",
    }


def get_recipient_addresses(db: Session, firm_id: uuid.UUID) -> list[str]:
    """Get the email addresses to send reminders to.

    If settings.reminder_recipient is set, all reminders go to that
    address. Otherwise, every staff user in the firm receives the
    reminder.
    """
    if settings.reminder_recipient:
        return [settings.reminder_recipient]

    users = (
        db.query(User)
        .filter(User.firm_id == firm_id, User.role == "staff")
        .all()
    )
    return [u.email for u in users]


def get_sms_reminder_levels(firm: Firm | None = None) -> list[int]:
    """Parse SMS reminder levels from the firm's column, falling back
    to settings.sms_reminder_levels when NULL or firm is None.

    E.g. "7,1" → [7, 1]. Same parsing logic as get_reminder_days —
    invalid entries are silently dropped.
    """
    raw = (
        firm.sms_reminder_levels
        if firm and firm.sms_reminder_levels
        else settings.sms_reminder_levels
    )
    levels: list[int] = []
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue
        try:
            levels.append(int(part))
        except ValueError:
            logger.warning("Invalid sms_reminder_levels entry: %r — skipping", part)
    return levels


def get_recipient_phones(db: Session, firm_id: uuid.UUID) -> list[str]:
    """Get the phone numbers of staff users who have one (ADR-0016).

    Only staff users with a non-null phone column are returned. SMS
    reminders are sent to these numbers; users without a phone get
    email only.
    """
    users = (
        db.query(User)
        .filter(User.firm_id == firm_id, User.role == "staff", User.phone.isnot(None))
        .all()
    )
    return [u.phone for u in users if u.phone]


def _sms_already_sent(db: Session, deadline_id: uuid.UUID, reminder_level: int) -> bool:
    """Check whether an SMS has already been sent for this deadline at
    this reminder level (ADR-0016 deduplication).

    Queries the sms_messages table's metadata JSONB for matching
    deadline_id and reminder_level. RLS scopes this to the current firm.
    """
    result = db.execute(
        sql_text(
            "SELECT 1 FROM sms_messages "
            "WHERE metadata->>'deadline_id' = :deadline_id "
            "AND metadata->>'reminder_level' = :reminder_level "
            "AND status IN ('sent', 'skipped', 'queued') "
            "LIMIT 1"
        ),
        {
            "deadline_id": str(deadline_id),
            "reminder_level": str(reminder_level),
        },
    )
    return result.first() is not None
