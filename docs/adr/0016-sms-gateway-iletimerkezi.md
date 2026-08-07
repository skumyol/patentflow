# 0014 — SMS gateway: iletiMerkezi

Status: Accepted

## Context

The reminder engine (spec 021) sends email reminders for approaching
deadlines. Email is unreliable for urgent notifications — it requires
the recipient to check their inbox. SMS is read within minutes by
~98% of recipients, making it the right channel for critical deadline
alerts.

The customer (Mert, Yedi Kıta Patent) explicitly asked for reminders
that are "impossible to overlook." Email alone does not meet this bar.
Browser sound alerts (spec 022) only work when the app is open. SMS
reaches the user regardless of whether they're at their computer.

KVKK applies to SMS: a phone number is personal data under Law No.
6698. Sending an SMS is a processing activity. However, deadline
reminders are transactional/informational (not commercial), so they
are exempt from İYS consent requirements under Law No. 6563. KVKK
still requires a lawful basis — contract performance or legitimate
interest covers deadline reminders to firm staff.

The deployment is a VPS (ADR-0003). The stack is Python 3.13 +
FastAPI + Procrastinate. No SMS library is in `pyproject.toml` yet.

## Decision

**Use iletiMerkezi as the SMS gateway provider, via their REST API.**

iletiMerkezi is a BTK-licensed Turkish SMS provider that has operated
for 13 years. Their API is JSON/REST, authenticates with an API key +
hash, and handles BTK/İYS/KVKK compliance at the infrastructure level.
Data is processed in Turkey — no cross-border transfer.

Concretely:

1. **iletiMerkezi REST API.** `POST https://api.iletimerkezi.com/v1/send-sms/json`.
   Authentication via API key + hash in the request body. The `iys`
   field is set to `"0"` (transactional, not commercial) for deadline
   reminders — no İYS consent required for transactional SMS.

2. **Procrastinate task for sending.** SMS sending is a background task
   on the `email` queue (same queue as email — both are notification
   channels). The task is idempotent: a `message_id` from iletiMerkezi
   in the SMS log prevents duplicate sends on retry.

3. **Per-firm SMS settings.** Same pattern as per-firm SMTP (ADR-0013):
   a `firm_sms_settings` table stores each firm's iletiMerkezi API key,
   hash, sender ID, and optional recipient phone override. Fallback to
   global env vars when per-firm settings are absent.

4. **SMS log table.** A new `sms_messages` table (tenant-scoped, RLS)
   records every SMS sent, with status, provider message ID, error, and
   metadata. Same pattern as the `emails` table.

5. **When `sms_api_key` is unset**, the SMS task logs a warning and
   marks the SMS as `skipped` — same pattern as email with
   `smtp_host=None`.

6. **No inbound SMS.** PatentFlow sends only. Replies are not processed.

## Alternatives considered

- **TurkeySMS.** Also BTK-licensed, KVKK-compliant, REST API. Rejected:
  iletiMerkezi has more detailed KVKK/İYS documentation, a longer
  operating history (13 years vs 8), and a more mature API (delivery
  reports, blacklist management, sender ID approval). TurkeySMS is a
  valid fallback if iletiMerkezi proves unsuitable.

- **BulkSMSTurkey.** Also BTK-licensed, supports SMS + WhatsApp + voice.
  Rejected for now: the API is newer and less documented. The
  multi-channel capability (WhatsApp, voice) is interesting for V2 but
  not needed for MVP deadline reminders.

- **Twilio.** Rejected: US-based, creates KVKK cross-border transfer.
  Same issue as SendGrid/SES for email (ADR-0009).

- **No SMS — email only.** Rejected: the customer explicitly asked for
  reminders that cannot be overlooked. Email does not meet this bar.

## Consequences

**Easier:**
- SMS reaches the user within seconds regardless of whether they're
  at their computer — the strongest "never miss" signal.
- iletiMerkezi handles BTK/İYS/KVKK compliance at the infrastructure
  level — PatentFlow doesn't need to build consent management.
- Transactional SMS (deadline reminders) is exempt from İYS consent,
  so no opt-in flow is needed for firm staff notifications.

**Harder:**
- A new provider dependency (iletiMerkezi API key, hash, sender ID).
  The firm admin must register with iletiMerkezi, get an API key, and
  approve a sender ID before SMS works.
- A new table (`sms_messages`), a new module (`app/sms.py`), and a new
  task. More surface area.
- SMS costs money per message (unlike email). The operator or firm
  must maintain iletiMerkezi balance/credits.
- Phone numbers must be collected from firm staff users. The `users`
  table needs a `phone` column.

**Locked in:**
- The iletiMerkezi API integration. Switching to a different SMS
  provider requires rewriting `app/sms.py`, but the `sms_messages`
  table and the `send_sms` interface stay the same.

## Revisit trigger

- iletiMerkezi API becomes unreliable or unavailable → switch to
  TurkeySMS or BulkSMSTurkey (same REST API pattern, different
  implementation in `app/sms.py`).
- A firm needs WhatsApp notifications → investigate BulkSMSTurkey's
  multi-channel API or a dedicated WhatsApp Business API integration.
- SMS delivery rate drops below 95% → investigate provider routing
  or switch providers.
- SMS volume exceeds 1000/day → negotiate bulk pricing or evaluate
  whether SMS is the right channel for all reminder levels (maybe
  email for 30/14-day, SMS only for 7/1-day and overdue).
