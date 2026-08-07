# 020 — Outbound email infrastructure

Status: Approved

## Problem

Spec 021 (deadline reminder engine) needs to send email. The backend has
no email-sending capability — no SMTP client, no email log, no template
renderer, no bounce handling. This spec builds the sending pipeline that
spec 021 and any future email feature (client notifications, audit
summaries) will use.

ADR-0009 decided: configurable SMTP relay via env vars, no hosted email
API, Procrastinate task for sending, plain-text only, log-based bounce
handling.

## Non-goals

- **No HTML email.** Plain-text only for MVP (ADR-0009 point 5). HTML
  templates with inline CSS, tracking pixels, and open-rate analytics are
  V2.
- **No inbound email.** PatentFlow sends only. Replies go to the firm's
  existing contact address via the `Reply-To` header.
- **No per-firm SMTP credentials.** One global SMTP config via env vars
  (ADR-0009). Per-firm "send from our domain" is V2.
- **No bounce webhook parsing.** Bounces are logged from the SMTP response
  code. Real-time bounce webhooks require a hosted provider API, which
  ADR-0009 rejected.
- **No email template editor UI.** Templates are Python string templates
  in `app/email_templates.py`. A UI editor is V2.
- **No user-facing email settings page.** SMTP config is operator-level
  (env vars), not user-level. A firm admin cannot change SMTP settings
  from the UI.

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

## Test plan

`tests/unit/test_email_templates.py`:
- `render_template("deadline_reminder", deadline_type="itiraz", ...)` →
  subject contains "itiraz", body contains the application number and
  due date.
- `render_template("unknown_key", ...)` → raises KeyError.
- Template with missing kwarg → raises KeyError (not silently empty).

`tests/unit/test_email_task.py` (mocked SMTP):
- Task with `smtp_host=None` → status='skipped', no SMTP connection
  attempted.
- Task with successful SMTP → status='sent', `smtp_message_id` set.
- Task with 5xx SMTP response → status='failed', no retry.
- Task records audit event with correct action.

`tests/integration/test_email_isolation.py`:
- Firm A's email row is invisible to firm B at the database level (RLS).
- `send_email` for firm A creates a row only firm A can see.

## New dependencies / infra

- **`aiosmtplib`** — async SMTP client for the Procrastinate task path.
  Justified by ADR-0009. Added via `uv add aiosmtplib`.
- One Alembic migration (new `emails` table + RLS policy).
- No new services. SMTP sending is a library call inside a Procrastinate
  task on the existing `email` queue.

## Resolved questions

1. **`smtp_from` default domain.** The default is `no-reply@patentflow.tr`
   — env-var override is sufficient; the default is a placeholder that
   production deployments must override.

2. **Email log retention.** 90 days for sent/failed emails, then
   auto-delete via a daily Procrastinate cleanup task. This is a separate
   concern from the audit log (which has its own retention). The cleanup
   task is not part of this spec — it's a TODO item for the KVKK retention
   policy.
