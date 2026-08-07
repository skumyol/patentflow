# 0009 — Email infrastructure: configurable SMTP relay

Status: Accepted (revised by ADR-0015 — see below)

> **Revision note (ADR-0015):** the original decision established SMTP
> relay as the base architecture. ADR-0015 expands this with per-firm
> SMTP credentials, HTML email support, and a documented path to a
> hosted API provider. The SMTP-relay base and KVKK reasoning in this
> ADR remain valid; ADR-0015 adds capability on top, it does not
> reverse the base decision.

## Context

Two upcoming specs need outbound email:

- **Spec 020** — outbound email infrastructure (sending pipeline, templates,
  bounce handling).
- **Spec 021** — deadline reminder engine (sends reminder emails N days
  before a deadline is due, escalates on overdue).

The KVKK research (§2.3 of the Turkish patent operations research note)
established that sending personal data abroad is a cross-border transfer
under KVKK Art. 8–9. Email containing client names, matter details, or
deadline information is personal data. Using a US-based provider (SendGrid,
AWS SES, Postmark) without a KVKK standard contract in place is a compliance
risk — the same issue identified for OpenRouter.

The deployment is a VPS (ADR-0003), not Kubernetes. The task queue is
Procrastinate on Postgres (ADR-0002), no Redis. The stack is Python 3.13 +
FastAPI. No email library is in `pyproject.toml` yet.

## Decision

**Use a configurable SMTP relay, not a hosted email API.** The system
connects to an SMTP server specified by environment variables. The
deployment operator chooses the SMTP provider — a Turkish SMTP relay, the
firm's own mail server, or a self-hosted Postfix on the VPS. PatentFlow
does not lock in a specific provider.

Concretely:

1. **SMTP connection via env vars.** `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`,
   `SMTP_PASSWORD`, `SMTP_FROM`, `SMTP_USE_TLS`. No provider SDK, no
   provider-specific API. The standard library `smtplib` + `email.mime`
   is sufficient; `aiosmtplib` for async sending from Procrastinate tasks.

2. **No hosted email API (SendGrid/SES/Postmark).** These are US-based and
   create a KVKK cross-border transfer. A Turkish SMTP relay or self-hosted
   Postfix keeps the data in Türkiye. If a deployment later chooses a
   foreign provider, that's the operator's KVKK decision — the code doesn't
   force it.

3. **Procrastinate task for sending.** Email sending is a background task
   enqueued on a `email` queue, same pattern as `ocr_high` and `ai_draft`.
   The task is idempotent: a `message_id` column on the email log prevents
   duplicate sends on retry. No new queue infrastructure.

4. **Bounce handling: log, don't auto-retry.** A bounced email is logged
   with the SMTP error response. The task does not auto-retry on permanent
   bounces (5xx) — a human decides whether to fix the address and resend.
   Transient bounces (4xx) get Procrastinate's built-in retry (2 attempts).
   No bounce webhook parsing — that requires a hosted provider's API.

5. **Plain-text emails only for MVP.** No HTML templates, no inline images,
   no tracking pixels. Deadline reminders are short, factual, Turkish-language
   plain text. HTML email is a V2 concern if open rates matter.

6. **No inbound email.** PatentFlow sends only. Replies go to the firm's
   existing email address (the `Reply-To` header is the firm's contact
   address, not a PatentFlow-managed inbox).

## Alternatives considered

- **AWS SES / SendGrid / Postmark (hosted API).** Rejected: US-based,
  creates KVKK cross-border transfer without a standard contract. Their
  bounce webhooks and deliverability stats are nice, but the compliance
  cost is not worth it for MVP-volume email (a few dozen reminders/day).

- **Self-hosted Postfix on the VPS.** Not rejected — this is a valid
  choice the operator can make within the SMTP-relay design. But
  PatentFlow doesn't ship or manage Postfix; the operator installs and
  configures it. Deliverability (SPF, DKIM, DMARC, IP reputation) is the
  operator's responsibility. The code just connects to `localhost:25`.

- **Firm's own SMTP server.** Not rejected — also valid. A firm with an
  existing mail server (Office 365, Google Workspace, on-prem Exchange)
  can point PatentFlow at it. This is the most KVKK-compliant option
  because the data never leaves the firm's infrastructure. Per-firm SMTP
  credentials are a V2 concern; MVP uses one global SMTP config.

- **Direct `smtplib` without `aiosmtplib`.** Rejected for the task path:
  Procrastinate tasks run sync, but `aiosmtplib` gives non-blocking SMTP
  in the worker. The sync `smtplib` is used for any request-path test
  sends (none currently planned, but the option is there).

## Consequences

**Easier:**
- No provider lock-in. The deployment chooses the SMTP server; the code
  doesn't care.
- No new service to run (unlike a separate email microservice). SMTP
  sending is a library call inside a Procrastinate task.
- KVKK compliance is the operator's choice, not the code's constraint.
  A Turkish VPS + Turkish SMTP relay = no cross-border transfer.

**Harder:**
- No bounce webhooks. Bounce handling is log-based, not real-time. The
  operator checks the email log for failures.
- No deliverability analytics. Open rates, click rates, and spam reports
  are not available. For deadline reminders (the MVP use case), delivery
  confirmation is sufficient — we need to know the SMTP server accepted
  the message, not whether the recipient opened it.
- No per-firm SMTP credentials. MVP uses one global SMTP config. A firm
  that wants email sent from their own domain needs V2.

**Locked in:**
- The SMTP-relay pattern. Moving to a hosted API later requires wrapping
  the sending interface, but the `send_email` function signature stays
  the same — only the implementation changes.

## Revisit trigger

- A second firm requires email from their own domain → add per-firm SMTP
  credentials.
- Bounce rate exceeds 5% of sent emails → invest in bounce webhook
  parsing (requires a hosted provider or a Postfix bounce handler).
- Email volume exceeds 1000/day → a hosted provider's batching and
  rate-limiting become worth the KVKK compliance work.
