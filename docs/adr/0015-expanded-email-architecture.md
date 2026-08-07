# 0013 — Expanded email architecture: per-firm SMTP, HTML, hosted API option

Status: Accepted

## Context

ADR-0009 established a configurable SMTP relay as the email
infrastructure, with global SMTP config via env vars, plain-text only,
and no hosted API. The email pipeline (spec 020) and reminder engine
(spec 021) are implemented on this base and working.

Customer feedback and product direction revealed four needs that the
original ADR deferred or rejected:

1. **Per-firm SMTP credentials.** A firm that wants email sent from
   their own domain (e.g. `vekil@yedikita.com.tr`) cannot do so with
   one global SMTP config. Each firm needs its own SMTP settings stored
   in the database, with fallback to the global env-var config when
   per-firm settings are absent.

2. **HTML email.** Plain-text reminders work for delivery, but HTML
   email with structured layout (deadline details, matter link, firm
   branding) improves readability and professionalism. The customer is
   a law firm — the email they forward to clients reflects on them.

3. **Hosted API as a documented future option.** The original ADR
   rejected hosted APIs (SendGrid/SES/Postmark) on KVKK grounds. The
   product owner has decided that a hosted API with a KVKK standard
   contract in place is acceptable. This does not mean switching now —
   it means the architecture should not prevent the switch later. The
   `send_email` interface stays the same; only the transport
   implementation changes.

4. **SMS notifications.** See ADR-0016 for the SMS gateway decision.
   This ADR covers the email-side changes; ADR-0016 covers SMS.

## Decision

**Expand the email architecture in four ways, keeping SMTP relay as
the base transport.**

### 1. Per-firm SMTP credentials

Add a `firm_smtp_settings` table (tenant-scoped, RLS-protected) that
stores per-firm SMTP connection parameters. When sending email, the
task checks for per-firm settings first; if none exist, it falls back
to the global env-var config. This lets each firm send from their own
domain without affecting other firms.

```sql
CREATE TABLE firm_smtp_settings (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    firm_id     UUID NOT NULL UNIQUE REFERENCES firms(id),
    smtp_host   VARCHAR(255) NOT NULL,
    smtp_port   INTEGER NOT NULL DEFAULT 587,
    smtp_user   VARCHAR(255) NOT NULL,
    smtp_password VARCHAR(255) NOT NULL,  -- encrypted at rest (see below)
    smtp_from   VARCHAR(255) NOT NULL,
    smtp_reply_to VARCHAR(255),
    smtp_use_tls BOOLEAN NOT NULL DEFAULT TRUE,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
```

**Password storage:** SMTP passwords are encrypted using
Fernet (symmetric encryption) with a key from the `SMTP_ENCRYPTION_KEY`
env var. They are not stored in plaintext. If the encryption key is
unset, per-firm SMTP settings cannot be saved (the API returns a 500
with a clear message). This is separate from user password hashing
(bcrypt) — SMTP passwords must be recoverable to send email, so they
are encrypted, not hashed.

A firm admin sets SMTP credentials via a new `PUT /settings/smtp`
endpoint. The credentials are never returned in GET responses — only a
boolean `smtp_configured` is exposed.

### 2. HTML email

Add an `html_body` column to the `emails` table. Templates now produce
both plain-text and HTML bodies. The plain-text body remains the
primary content (MIME multipart/alternative); HTML is the styled
alternative for email clients that render it.

Templates gain an `html_template` field alongside the existing
`body_template`. HTML templates use Python `str.format` (same as
plain-text) with inline CSS — no external stylesheets, no tracking
pixels, no JavaScript. The HTML is simple: a header, the deadline
details in a table, and a footer.

### 3. Hosted API as a future option

The `send_email` function signature does not change. The transport
implementation (`_smtp_send`) is the only piece that would change if a
hosted API is adopted later. The `emails` table already records
`smtp_message_id` and `smtp_error` — these fields work for any
transport, not just SMTP.

When a hosted API is adopted, a new `_hosted_send` function replaces
`_smtp_send`, selected by a `EMAIL_TRANSPORT=smtp|hosted` env var.
No other code changes. This is not built now — it is documented as the
migration path.

### 4. SMS notifications (cross-reference ADR-0016)

SMS is a separate channel, not a replacement for email. See ADR-0016
for the SMS gateway provider decision (iletiMerkezi). The reminder
engine (spec 021) sends both email and SMS; the deduplication logic
extends to both channels.

## Alternatives considered

- **Keep ADR-0009 as-is, defer all four to V2.** Rejected: the product
  owner has decided these are needed now, not later. The customer is a
  law firm where email professionalism and per-domain sending matter.

- **Replace SMTP with a hosted API now.** Rejected: SMTP relay works
  and is KVKK-safe with a Turkish provider. Switching now means
  rebuilding working code for no customer benefit. The hosted API is
  documented as a future option, not built now.

- **Store SMTP passwords in plaintext.** Rejected: a database breach
  would expose every firm's email credentials. Fernet encryption with
  a separate key is the minimum acceptable security posture.

- **Use Jinja2 for HTML templates.** Rejected for now: the templates
  are simple (header, table, footer) and `str.format` is already in
  use for plain-text. Adding Jinja2 is a dependency for no gain at
  current template complexity. Revisit if templates grow beyond
  what `str.format` handles cleanly.

## Consequences

**Easier:**
- Each firm can send email from their own domain — a real customer
  need for a law firm forwarding communications to clients.
- HTML email improves readability and professional appearance.
- The hosted API migration path is clear — no architecture change
  needed when the switch happens, only a transport swap.

**Harder:**
- SMTP password encryption adds a new env var (`SMTP_ENCRYPTION_KEY`)
  and a new dependency (`cryptography` for Fernet). The key must be
  managed by the operator and must not be lost — losing it means
  losing access to all stored SMTP passwords.
- Per-firm SMTP settings add a new table, a new endpoint, and a new
  settings UI. More surface area for bugs.
- HTML templates double the template maintenance burden — each
  template needs both plain-text and HTML versions.

**Locked in:**
- The `send_email` interface signature. Future transport changes
  (hosted API, SMS-via-email-gateway) do not change the caller's code.
- The Fernet encryption choice for SMTP passwords. Switching to a
  different encryption scheme requires re-encrypting all stored
  passwords.

## Revisit trigger

- A firm reports that HTML email renders poorly in their email client
  → investigate client-specific rendering issues, possibly simplify
  HTML templates.
- The `SMTP_ENCRYPTION_KEY` is lost → all per-firm SMTP credentials
  must be re-entered. Document this in the deployment guide.
- A hosted API is adopted → write the `_hosted_send` implementation
  and add the `EMAIL_TRANSPORT` env var. The rest of the code stays
  the same.
