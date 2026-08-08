# Spec 028 — Zero-Miss Reminder Escalation with Audit Trail

Status: Implemented

## Problem

The deadline reminder engine (spec 021) sends email and SMS reminders at
configurable intervals (30, 14, 7, 1 days before, then overdue escalation
on day -1 and weekly). However, there is no distinct audit event for the
**escalation** moment — when a deadline crosses from "approaching" to
"overdue". The existing `deadline.reminder` audit event is logged for
every reminder, but there's no way to query "which deadlines escalated
to overdue on a given day" without parsing reminder levels.

Additionally, for a "zero-miss" guarantee, the firm needs confidence that:
1. Every overdue deadline has a visible escalation audit event.
2. Deadlines that are overdue and still pending after the first
   escalation get a weekly `deadline.escalated` audit event (not just a
   reminder) so the escalation trail is distinct from routine reminders.

## Solution

### Escalation Audit Events

The `send_deadline_reminders` task now records a distinct
`deadline.escalated` audit event (in addition to `deadline.reminder`)
when a candidate is overdue (`is_overdue = True`). This event captures:

- `reminder_level`: the escalation level (negative for overdue)
- `days_until_due`: negative number of days overdue
- `deadline_type`: the type of deadline
- `application_no`: the matter's application number

This makes it trivial to query: `SELECT * FROM audit_events WHERE action
= 'deadline.escalated'` to see all escalations.

### Deduplication of Escalation Events

The escalation audit event is deduplicated by checking whether a
`deadline.escalated` audit event already exists for this deadline at
this reminder level. This prevents duplicate escalation events on task
retries (same pattern as email/SMS deduplication).

### Zero-Miss Verification

The existing reminder engine already covers:
- Pre-due-date reminders at 30, 14, 7, 1 days (email + SMS)
- Overdue escalation on day -1 (email + SMS)
- Weekly re-escalation at 7, 14, 21... days overdue (email + SMS)
- Deduplication by deadline_id + reminder_level

The escalation audit trail adds the visibility layer: a firm partner can
audit "did we escalate this deadline?" without parsing email logs.

## Acceptance Criteria

1. When a deadline is overdue and a reminder fires, a
   `deadline.escalated` audit event is recorded in addition to
   `deadline.reminder`.
2. Escalation events are deduplicated by deadline_id + reminder_level
   (no duplicates on task retries).
3. Non-overdue reminders do NOT generate `deadline.escalated` events
   (only `deadline.reminder`).
4. The escalation audit event payload includes `days_until_due`,
   `reminder_level`, `deadline_type`, and `application_no`.
