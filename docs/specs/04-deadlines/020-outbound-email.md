# 020 — Outbound email infrastructure

Status: Done (ADR-0015/0016 revision implemented: per-firm SMTP + SMS
settings with RLS, Fernet-encrypted passwords, HTML multipart, iletiMerkezi
gateway, users.phone)

> **Revision note (ADR-0015):** the original spec built a plain-text,
> global-SMTP email pipeline. ADR-0015 expands this with per-firm SMTP
> credentials, HTML email, and SMS notifications (ADR-0016). Sections
> marked **[ADR-0015]** or **[ADR-0016]** are the revision. The original
> pipeline (emails table, Procrastinate task, audit events) remains
> unchanged.

## Problem

Spec 021 (deadline reminder engine) needs to send email and SMS. The
backend has no email-sending capability — no SMTP client, no email
log, no template renderer, no bounce handling. This spec builds the
sending pipeline that spec 021 and any future email feature (client
notifications, audit summaries) will use.

ADR-0009 decided: configurable SMTP relay via env vars, no hosted
email API, Procrastinate task for sending, log-based bounce handling.
ADR-0015 expands: per-firm SMTP credentials, HTML email, hosted API
as a documented future option. ADR-0016 adds SMS via iletiMerkezi.

## Non-goals

- **No inbound email.** PatentFlow sends only. Replies go to the firm's
  existing contact address via the `Reply-To` header.
- **No bounce webhook parsing.** Bounces are logged from the SMTP
  response code. Real-time bounce webhooks require a hosted provider
  API, which is a future option (ADR-0015) but not built now.
- **No email template editor UI.** Templates are Python string
  templates in `app/email_templates.py`. A UI editor is V2.
- **No hosted API implementation.** ADR-0015 documents the migration
  path (`_hosted_send` replacing `_smtp_send`), but the hosted API is
  not built now. SMTP relay remains the transport.
- **No tracking pixels or open-rate analytics.** HTML email is for
  readability, not surveillance.

## Interface / contract

### Settings (`app/core/settings.py`)

New env vars:

```python
smtp_host: str | None = None          # e.g. "smtp.firm.com.tr" or "localhost"
smtp_port: int = 587
smtp_user: str | None = None
smtp_password: str | None = None
smtp_from: str = "no-reply@patentflow.tr"  # From header
smtp_use_tls: bool = True
smtp_reply_to: str | None = None      # Reply-To header; if None, no Reply-To
```

When `smtp_host` is unset, the email task logs a warning and marks the
email as `skipped` (not `failed`). This lets development run without an
SMTP server — the email log records what *would* have been sent.

### Email log table — `emails`

New table, tenant-scoped via `firm_id`, covered by RLS (ADR-0004).

```sql
CREATE TABLE emails (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    firm_id         UUID NOT NULL REFERENCES firms(id),
    to_address      VARCHAR(255) NOT NULL,
    subject         VARCHAR(200) NOT NULL,
    body            TEXT NOT NULL,
    template_key    VARCHAR(50) NOT NULL,   -- e.g. "deadline_reminder"
    status          VARCHAR(20) NOT NULL DEFAULT 'queued',
                    -- queued | sent | failed | skipped
    smtp_message_id VARCHAR(255),           -- from SMTP server on success
    smtp_error       TEXT,                  -- error response on failure
    sent_at         TIMESTAMPTZ,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    metadata        JSONB NOT NULL DEFAULT '{}'::jsonb
                    -- template-specific data (deadline_id, days_until_due, etc.)
);
```

RLS policy: same pattern as `deadlines` and `audit_events` — firm-isolated
by `firm_id`. The migration adds the policy using the existing
`app.firm_id` session variable.

### Model (`app/models.py`)

```python
class Email(Base):
    __tablename__ = "emails"
    id: Mapped[uuid.UUID] = _uuid_pk()
    firm_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("firms.id"), nullable=False)
    to_address: Mapped[str] = mapped_column(String(255), nullable=False)
    subject: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    template_key: Mapped[str] = mapped_column(String(50), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="queued", server_default="queued")
    smtp_message_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    smtp_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    metadata_: Mapped[dict] = mapped_column("metadata", JSONB, default=dict, server_default="{}")
```

### Email sending module — `app/email.py`

```python
async def send_email(
    db: Session,
    *,
    firm_id: uuid.UUID,
    to_address: str,
    subject: str,
    body: str,
    template_key: str,
    metadata: dict | None = None,
) -> Email:
    """Create an Email row (status=queued) and enqueue a Procrastinate task.
    Returns the Email row. The task does the actual SMTP send."""

def _render_template(template_key: str, **kwargs) -> tuple[str, str]:
    """Render a plain-text email template. Returns (subject, body).
    Raises KeyError if template_key is unknown."""

async def _smtp_send(email: Email) -> None:
    """Connect to SMTP server, send the message, update the Email row.
    Called by the Procrastinate task."""
```

### Procrastinate task — `app/tasks.py`

```python
@procrastinate_app.task(queue="email", retry=2)
def send_email_task(email_id: str, firm_id: str) -> None:
    """Load the Email row, connect to SMTP, send, update status.
    On 4xx SMTP response: re-raise for Procrastinate retry.
    On 5xx SMTP response: mark as failed, do not retry.
    On missing smtp_host: mark as skipped, log warning."""
```

The task sets `app.firm_id` for RLS before loading the Email row, same
pattern as `process_document_ocr` and `generate_ai_draft` (ADR-0004).

### Templates — `app/email_templates.py`

```python
TEMPLATES: dict[str, EmailTemplate] = {
    "deadline_reminder": EmailTemplate(
        subject_template="{deadline_type} süresi yaklaşıyor — {application_no}",
        body_template=(
            "Sayın vekil,\n\n"
            "{application_no} numaralı dosyada {deadline_type} süresi "
            "{due_date} tarihinde dolacaktır ({days_until_due} gün kaldı).\n"
            "Açıklama: {description}\n\n"
            "PatentFlow TR\n"
        ),
    ),
    # Future templates: "deadline_overdue", "client_notification", etc.
)
```

`EmailTemplate` is a frozen dataclass with `subject_template` and
`body_template` as `str.format`-style templates. The caller passes the
kwargs; `_render_template` does the formatting.

### Audit

Email sends record an `email.send` audit event with `target_type="email"`
and `metadata={"template_key": ..., "to_address": ...}`. Skipped emails
record `email.skip`. Failed emails record `email.fail` with the SMTP error.

### Per-firm SMTP settings — **[ADR-0015]**

New table `firm_smtp_settings`, tenant-scoped via `firm_id`, RLS-protected.

```sql
CREATE TABLE firm_smtp_settings (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    firm_id       UUID NOT NULL UNIQUE REFERENCES firms(id),
    smtp_host     VARCHAR(255) NOT NULL,
    smtp_port     INTEGER NOT NULL DEFAULT 587,
    smtp_user     VARCHAR(255) NOT NULL,
    smtp_password TEXT NOT NULL,            -- Fernet-encrypted
    smtp_from     VARCHAR(255) NOT NULL,
    smtp_reply_to VARCHAR(255),
    smtp_use_tls  BOOLEAN NOT NULL DEFAULT TRUE,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
```

The sending task checks for per-firm settings first. If none exist, it
falls back to the global env-var config (`settings.smtp_host`, etc.).

**Password encryption:** SMTP passwords are encrypted using Fernet
(`cryptography` package) with a key from `SMTP_ENCRYPTION_KEY` env var.
Stored as `TEXT` in the database. Never returned in API responses —
`GET /settings/smtp` returns only `{"smtp_configured": true/false}`.

New endpoint: `PUT /settings/smtp` (staff only) — accepts SMTP settings,
encrypts the password, stores the row. `DELETE /settings/smtp` removes
per-firm settings (reverts to global config).

New env var: `SMTP_ENCRYPTION_KEY` — Fernet key for encrypting SMTP
passwords. Required when per-firm SMTP is used. If unset, `PUT
/settings/smtp` returns 500 with a clear error message.

### HTML email — **[ADR-0015]**

The `emails` table gains an `html_body TEXT` column (nullable — plain-
text-only templates leave it NULL). The `EmailTemplate` dataclass gains
an `html_template: str | None` field. When present, `render_template`
returns `(subject, body, html_body)`; when absent, `html_body` is None.

The SMTP send creates a `multipart/alternative` message with both
plain-text and HTML parts. Email clients that render HTML show the
styled version; clients that don't show the plain-text version.

HTML templates use `str.format` with inline CSS — no external
stylesheets, no tracking pixels. The HTML is simple: a header with the
firm name, a table with deadline details, and a footer.

### SMS gateway — **[ADR-0016]**

New table `sms_messages`, tenant-scoped via `firm_id`, RLS-protected.

```sql
CREATE TABLE sms_messages (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    firm_id         UUID NOT NULL REFERENCES firms(id),
    to_phone        VARCHAR(20) NOT NULL,   -- E.164 format: 905XXXXXXXXX
    body            VARCHAR(160) NOT NULL,  -- SMS length limit
    template_key    VARCHAR(50) NOT NULL,
    status          VARCHAR(20) NOT NULL DEFAULT 'queued',
                    -- queued | sent | failed | skipped
    provider_message_id VARCHAR(255),       -- iletiMerkezi order ID
    provider_error  TEXT,
    sent_at         TIMESTAMPTZ,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    metadata        JSONB NOT NULL DEFAULT '{}'::jsonb
);
```

New table `firm_sms_settings`, tenant-scoped, RLS-protected:

```sql
CREATE TABLE firm_sms_settings (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    firm_id       UUID NOT NULL UNIQUE REFERENCES firms(id),
    api_key       TEXT NOT NULL,            -- iletiMerkezi API key
    api_hash      TEXT NOT NULL,            -- iletiMerkezi API hash
    sender_id     VARCHAR(11) NOT NULL,     -- approved sender ID
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
```

New module `app/sms.py`:

```python
def send_sms(
    db: Session, *, firm_id: uuid.UUID,
    to_phone: str, body: str, template_key: str,
    metadata: dict | None = None,
) -> SmsMessage:
    """Create an SmsMessage row (status=queued) and enqueue the send task."""

async def _iletimerkezi_send(sms: SmsMessage, settings: FirmSmsSettings) -> tuple[str | None, str | None]:
    """Call iletiMerkezi POST /v1/send-sms/json. Returns (message_id, error).
    Sets iys='0' (transactional). When api_key is unset, returns (None, None)
    → status='skipped'."""
```

New Procrastinate task:

```python
@procrastinate_app.task(queue="email", retry=2)
def send_sms_task(sms_id: str, firm_id: str) -> None:
    """Load the SmsMessage row, call iletiMerkezi, update status."""
```

The `users` table gains a `phone VARCHAR(20)` column (nullable) for
staff users. The reminder engine uses this to send SMS reminders.

New env vars (global fallback when per-firm SMS settings are absent):
```python
sms_api_key: str | None = None
sms_api_hash: str | None = None
sms_sender_id: str | None = None
```

## Acceptance criteria

- [ ] `emails` table exists with RLS policy scoped to `firm_id`.
- [ ] `send_email` creates an Email row and enqueues the Procrastinate task.
- [ ] The task connects to the SMTP server from env vars and sends the
      message.
- [ ] On success: `status='sent'`, `smtp_message_id` populated, `sent_at`
      set.
- [ ] On 5xx SMTP error: `status='failed'`, `smtp_error` set, no retry.
- [ ] On 4xx SMTP error: Procrastinate retries (up to 2); after retries
      exhausted, `status='failed'`.
- [ ] On missing `smtp_host`: `status='skipped'`, warning logged, no
      error raised.
- [ ] `send_email` records an `email.send` (or `email.skip` / `email.fail`)
      audit event.
- [ ] Cross-firm isolation: a task for firm A cannot load firm B's Email
      row (RLS).
- [ ] `_render_template("deadline_reminder", ...)` produces a subject and
      body with the kwargs substituted.
- [ ] **[ADR-0015]** `firm_smtp_settings` table exists with RLS. Per-firm
      SMTP settings are used when present; global env vars are the fallback.
- [ ] **[ADR-0015]** `PUT /settings/smtp` stores encrypted SMTP credentials.
      `GET /settings/smtp` returns only `smtp_configured`, never the password.
- [ ] **[ADR-0015]** HTML email body is sent as `multipart/alternative`
      alongside plain-text. Email clients see the appropriate part.
- [ ] **[ADR-0016]** `sms_messages` table exists with RLS. `send_sms`
      creates a row and enqueues the task.
- [ ] **[ADR-0016]** SMS task calls iletiMerkezi API with `iys='0'`
      (transactional). On success: `status='sent'`,
      `provider_message_id` set.
- [ ] **[ADR-0016]** On missing `sms_api_key`: `status='skipped'`, warning
      logged.
- [ ] **[ADR-0016]** `firm_sms_settings` table exists with RLS. Per-firm
      SMS settings are used when present; global env vars are the fallback.

## Test plan

`tests/unit/test_email_templates.py`:
- `render_template("deadline_reminder", deadline_type="itiraz", ...)` →
  subject contains "itiraz", body contains the application number and
  due date.
- `render_template("unknown_key", ...)` → raises KeyError.
- Template with missing kwarg → raises KeyError (not silently empty).
- **[ADR-0015]** HTML template renders with inline CSS and substituted
  kwargs.

`tests/unit/test_email_task.py` (mocked SMTP):
- Task with `smtp_host=None` → status='skipped', no SMTP connection
  attempted.
- Task with successful SMTP → status='sent', `smtp_message_id` set.
- Task with 5xx SMTP response → status='failed', no retry.
- Task records audit event with correct action.
- **[ADR-0015]** Task with per-firm SMTP settings → uses per-firm host,
  not global.
- **[ADR-0015]** Task with per-firm SMTP settings + HTML body → sends
  multipart/alternative.

`tests/unit/test_sms.py` (mocked iletiMerkezi):
- `send_sms` creates row and enqueues task.
- Task with `sms_api_key=None` → status='skipped'.
- Task with successful API call → status='sent', `provider_message_id` set.
- Task with API error → status='failed'.

`tests/integration/test_email_isolation.py`:
- Firm A's email row is invisible to firm B at the database level (RLS).
- `send_email` for firm A creates a row only firm A can see.
- **[ADR-0015]** Firm A's SMTP settings are invisible to firm B (RLS).
- **[ADR-0016]** Firm A's SMS messages are invisible to firm B (RLS).

## New dependencies / infra

- **`aiosmtplib`** — async SMTP client for the Procrastinate task path.
  Justified by ADR-0009. Added via `uv add aiosmtplib`.
- **`cryptography`** — Fernet encryption for per-firm SMTP passwords
  (ADR-0015). Added via `uv add cryptography`.
- **`httpx`** — HTTP client for iletiMerkezi SMS API (ADR-0016). Already
  in `pyproject.toml` as a FastAPI dependency.
- Alembic migrations:
  - `emails` table + RLS (original spec 020, already applied).
  - `firm_smtp_settings` table + RLS **[ADR-0015]**.
  - `sms_messages` table + RLS **[ADR-0016]**.
  - `firm_sms_settings` table + RLS **[ADR-0016]**.
  - `users.phone` column **[ADR-0016]**.
  - `emails.html_body` column **[ADR-0015]**.
- No new services. SMTP and SMS sending are library/API calls inside
  Procrastinate tasks on the existing `email` queue.

## Resolved questions

1. **`smtp_from` default domain.** The default is `no-reply@patentflow.tr`
   — env-var override is sufficient; the default is a placeholder that
   production deployments must override.

2. **Email log retention.** 90 days for sent/failed emails, then
   auto-delete via a daily Procrastinate cleanup task. This is a separate
   concern from the audit log (which has its own retention). The cleanup
   task is not part of this spec — it's a TODO item for the KVKK retention
   policy.
