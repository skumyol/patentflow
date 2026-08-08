# 021 — Deadline reminder engine

Status: Done (ADR-0016 revision implemented: SMS channel for 7/1-day and
overdue levels, independent per-channel deduplication)

> **Revision note (ADR-0016):** the original spec sent email reminders
> only. ADR-0016 adds SMS as a second notification channel for critical
> reminder levels (7-day, 1-day, overdue). SMS is not a replacement for
> email — both channels fire for the same deadline. The deduplication
> logic extends to cover both channels independently.

## Problem

Deadlines have a `reminder_sent` column that has never been used. There is
no mechanism to notify firm staff before a deadline is due. Spec 022
handles in-app urgency alerts (visual + sound), but that only works when
the user is looking at the app. Email reminders reach the user when they're
not logged in — which is most of the time. SMS reminders reach the user
within seconds regardless of whether they're at their computer.

This spec builds a daily Procrastinate task that scans for deadlines
approaching their due date and sends reminder emails via the spec 020
email pipeline and SMS via the spec 020 SMS gateway (ADR-0016). It also
handles overdue escalation.

## Non-goals

- **No client-facing reminders.** Reminders go to firm staff only. Clients
  see deadlines through the client portal (spec 010); reminding clients
  directly is the firm's responsibility, not PatentFlow's.
- **No configurable per-deadline reminder schedule.** The reminder days
  (30, 14, 7, 1) are global defaults set via env vars. A per-deadline
  "remind me N days before" field is V2.
- **No reminder UI settings page.** The reminder days are env-var
  configured by the operator. A firm-admin settings page is V2.
- **No re-notification of the same urgency level.** Once a 7-day reminder
  is sent, the 7-day reminder is not re-sent. The `reminder_sent` column
  tracks whether *any* reminder has been sent; the email and SMS logs
  track which specific reminder levels were sent on each channel.
- **No weekend/holiday skipping.** The task runs daily and sends reminders
  regardless of whether the due date falls on a weekend. Turkish official
  holidays are not considered — a deadline due on a Sunday is still due
  on Sunday.
- **No SMS for 30-day and 14-day reminders.** SMS is reserved for urgent
  levels (7-day, 1-day, overdue). Early reminders are email-only to
  avoid SMS cost for low-urgency notifications.

## Interface / contract

### Settings (`app/core/settings.py`)

```python
# Reminder days: how many days before due_date to send each reminder.
# Comma-separated, parsed into a sorted list. Default: 30, 14, 7, 1.
reminder_days: str = "30,14,7,1"

# Who receives reminder emails. If None, reminders are sent to every
# staff user in the firm. A specific address overrides this.
reminder_recipient: str | None = None

# SMS reminder levels: which reminder levels also send SMS.
# Comma-separated. Default: "7,1" (7-day and 1-day get SMS; 30/14 are
# email-only). Overdue always sends SMS.
sms_reminder_levels: str = "7,1"
```

### Reminder logic — `app/reminders.py` (new module)

```python
def get_reminder_days() -> list[int]:
    """Parse settings.reminder_days into a sorted descending list.
    E.g. "30,14,7,1" → [30, 14, 7, 1]."""

def find_deadlines_for_reminder(
    db: Session, today: date, reminder_days: list[int]
) -> list[ReminderCandidate]:
    """Query deadlines that need a reminder today.

    A deadline needs a reminder when:
    - status = 'pending' (not needs_review, not completed, not cancelled)
    - days_until_due = (due_date - today).days matches one of reminder_days
    - no email has been sent for this deadline at this reminder level
      (checked via emails.metadata->>'deadline_id' and
       emails.metadata->>'reminder_days')

    Returns a list of ReminderCandidate dataclasses with:
    - deadline (Deadline)
    - file (PatentFile)
    - days_until_due (int, can be negative for overdue)
    - reminder_level (int, the matching reminder_days value)
    """

def build_reminder_context(
    candidate: ReminderCandidate, firm: Firm
) -> dict:
    """Build the template kwargs for the deadline_reminder template.
    Returns: {
        deadline_type, application_no, due_date, description,
        days_until_due, firm_name,
    }"""
```

### Overdue escalation

When `days_until_due < 0` (deadline is overdue), the reminder subject
changes to include "GECİKMİŞ" (overdue). The first overdue reminder is
sent the day after the due date. Subsequent overdue reminders are sent
every 7 days (not daily — that would spam). This is hardcoded, not
configurable — the escalation cadence is a product decision, not an
operator setting.

The overdue check is:
- `days_until_due == -1` → first overdue reminder
- `days_until_due < 0 and (-days_until_due) % 7 == 0` → weekly escalation

### Procrastinate task — `app/tasks.py`

```python
@procrastinate_app.task(queue="email", retry=1)
def send_deadline_reminders(firm_id: str | None = None) -> None:
    """Daily reminder scan. If firm_id is None, runs for all firms.
    If firm_id is provided, runs for that firm only (used for manual
    testing and per-firm retry).

    For each firm:
    1. Set app.firm_id for RLS.
    2. Query deadlines needing reminders today.
    3. For each candidate: render template, call send_email, record
       reminder level in emails.metadata.
    4. **[ADR-0016]** If the reminder level is in sms_reminder_levels
       (or the deadline is overdue), also call send_sms for each staff
       user with a phone number. Record reminder level in
       sms_messages.metadata.
    5. Update deadline.reminder_sent = True after the first reminder.
    """
```

The task is registered on the `email` queue alongside `send_email_task`
from spec 020. It's scheduled daily via Procrastinate's cron-like
defer mechanism (or an external cron job that calls the task — the
scheduling mechanism is an operator concern, not a code concern).

### Email metadata

Each reminder email's `emails.metadata` JSONB contains:

```json
{
    "deadline_id": "uuid",
    "reminder_level": 7,
    "days_until_due": 7,
    "file_id": "uuid",
    "application_no": "2023/01234"
}
```

The `reminder_level` key is what prevents duplicate sends: before sending,
the task checks whether an email with `metadata->>'deadline_id' =
:deadline_id AND metadata->>'reminder_level' = :level` already exists.

### Audit

Each reminder send records a `deadline.reminder` audit event:

```python
record_audit(
    db,
    firm_id=firm_id,
    actor=None,  # system action
    action="deadline.reminder",
    target_type="deadline",
    target_id=deadline.id,
    metadata={"reminder_level": level, "days_until_due": days_until_due},
)
```

### Frontend

No frontend changes. The reminder engine is entirely backend. The
existing in-app urgency alerts (spec 022) handle the visual side.

## Acceptance criteria

- [ ] `send_deadline_reminders` task runs and sends emails for deadlines
      matching the configured reminder days.
- [ ] A deadline due in 7 days triggers a 7-day reminder email.
- [ ] A deadline due in 7 days that already has a 7-day reminder email in
      the log does not get a duplicate.
- [ ] A deadline with `status='needs_review'` does not trigger reminders
      (it's not confirmed yet).
- [ ] A deadline with `status='completed'` or `status='cancelled'` does
      not trigger reminders.
- [ ] An overdue deadline triggers an "GECİKMİŞ" subject reminder on day
      -1 and every 7 days thereafter.
- [ ] `deadline.reminder_sent` is set to True after the first reminder.
- [ ] Each reminder records a `deadline.reminder` audit event.
- [ ] When `reminder_recipient` is set, all reminders go to that address.
      When unset, reminders go to every staff user in the firm.
- [ ] When `smtp_host` is unset, reminders are logged as `skipped` (not
      `failed`), and the deadline's `reminder_sent` is still set to True
      (to prevent a flood of skipped emails on the next run).
- [ ] **[ADR-0016]** A 7-day or 1-day deadline triggers both an email
      and an SMS (if the staff user has a phone number and SMS is
      configured).
- [ ] **[ADR-0016]** A 30-day or 14-day deadline triggers email only
      (no SMS).
- [ ] **[ADR-0016]** An overdue deadline triggers both email and SMS.
- [ ] **[ADR-0016]** SMS deduplication: a 7-day SMS already sent is not
      re-sent, even if the email deduplication check is independent.
- [ ] **[ADR-0016]** When `sms_api_key` is unset, SMS is logged as
      `skipped` (not `failed`), and email still sends normally.

## Test plan

`tests/unit/test_reminders.py`:
- `get_reminder_days()` parses "30,14,7,1" → [30, 14, 7, 1].
- `get_reminder_days()` handles whitespace and single value.
- `find_deadlines_for_reminder` with a deadline due in 7 days → candidate
  with `reminder_level=7`.
- `find_deadlines_for_reminder` with a deadline due in 7 days that already
  has a 7-day reminder email → no candidate (deduplication).
- `find_deadlines_for_reminder` skips `needs_review`, `completed`,
  `cancelled` deadlines.
- Overdue: deadline due yesterday → candidate with `days_until_due=-1`.
- Overdue: deadline due 8 days ago → candidate with
  `days_until_due=-8` (8 % 7 == 1, not 0 → no reminder).
- Overdue: deadline due 7 days ago → candidate with
  `days_until_due=-7` (7 % 7 == 0 → weekly escalation reminder).

`tests/unit/test_reminder_task.py` (mocked email sending):
- Task with no deadlines due → no emails sent.
- Task with a deadline due in 7 days → one email enqueued, audit event
  recorded, `reminder_sent` set to True.
- Task with `smtp_host=None` → email status='skipped', `reminder_sent`
  still set to True.

`tests/integration/test_reminder_isolation.py`:
- Firm A's deadlines do not trigger reminders for firm B.
- The task sets `app.firm_id` before querying (RLS).

## New dependencies / infra

- Depends on spec 020 (email infrastructure) being implemented first.
- No new libraries. Uses `app/email.py` and `app/email_templates.py`
  from spec 020.
- No new tables. Uses the `emails` table from spec 020 for deduplication
  checks. The `deadlines.reminder_sent` column already exists.
- Scheduling: the task is deferred daily. The operator runs a cron job
  that calls `uv run procrastinate defer app.tasks.send_deadline_reminders`
  or uses Procrastinate's built-in cron defer mechanism. This is an
  operator concern documented in the deployment guide, not code.

## Resolved questions

1. **Reminder recipient when `reminder_recipient` is unset.** Reminders
   go to every staff user in the firm. Adding an assignee field is V2 —
   for MVP, the whole firm gets the reminder, which is better than nobody
   getting it.

2. **Should `needs_review` deadlines get reminders?** No. Only `pending`
   deadlines get reminders. The review queue (spec 023) is the UI for
   `needs_review` deadlines; email reminders are for confirmed deadlines
   that need action.

3. **Due date changed after reminder sent.** Deduplication is by
   `reminder_level + deadline_id`, not by `due_date`. If the date moves,
   the same level won't re-fire. The operator can manually send a
   reminder or wait for the next reminder level. Fixing this properly
   requires tracking `reminder_level + due_date_hash`, which is
   over-engineering for MVP.
