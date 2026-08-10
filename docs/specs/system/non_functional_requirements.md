# Non-Functional Requirements

Status: Living document  
Spec ID: SYS-NFR-001

## Performance

- Dashboard loads under 2 seconds for 95th percentile with 10,000 matters.
- Matter cockpit loads under 2 seconds excluding document preview.
- Document upload should support at least 50 MB files in MVP.
- AI draft generation should stream partial output where possible.
- Background extraction jobs should show progress and not block UI.

## Reliability

- No deadline should be deleted permanently without audit.
- Deadline recalculation must preserve previous value and reason.
- AI failure must not block manual workflow.
- Document upload should be resumable in later version.

## Security

- Role-based access control.
- Matter-level permissions.
- Encrypted transport.
- Encrypted storage.
- Audit log for sensitive actions.
- Configurable data retention.
- Secrets stored outside source code.

## Privacy

- AI context limited to user-permitted matter data.
- Client portal exposes only approved fields.
- Export logs are retained.
- PII and confidential legal documents require controlled access.

## Availability

MVP target: 99.5% monthly availability unless on-premise constraints differ.

## Localization

- Turkish first.
- English optional in MVP but needed for foreign client emails.
- All dates should show timezone and locale explicitly.
- Avoid ambiguous date formats.

## Observability

- Structured logs.
- Error tracking.
- Job queue metrics.
- AI token usage metrics.
- Deadline reminder delivery metrics.
- Audit-event health checks.

## Accessibility

- Keyboard-accessible core flows.
- Sufficient contrast.
- Clear form labels.
- No critical information only by color.

---

## Implementation status (2026-08-10)

Honest state of each requirement. "Not measured" means no test or instrumentation exists —
not that the target is missed.

| Requirement | State |
|---|---|
| Dashboard/cockpit under 2s at 10,000 matters | **Not measured.** Deadline list uses virtualization (VirtualList); no load test at 10K matters |
| 50 MB document upload | **Met** — enforced while streaming, oversize rejected with `FILE_TOO_LARGE` |
| AI generation streams partial output | **Not built** — generation is a single blocking call via Procrastinate task |
| Background extraction shows progress, does not block the UI | **Met** — OCR/extraction runs as Procrastinate task; UI polls via WebSocket |
| No deadline deleted without audit | **Met** — deadlines are cancelled, never deleted; every change is audited |
| Deadline recalculation preserves the previous value and reason | **Met** — `previous_due_date` + mandatory `override_reason` |
| AI failure must not block manual workflow | **Met** — failed drafts degrade to error status; user can retry |
| Resumable upload | Not built (specified as "later version") |
| RBAC and matter-level permissions | **Met** — RLS-enforced, 450 tests including tenant isolation |
| Encrypted transport | **Deployment concern** — TLS terminates outside the app (reverse proxy) |
| Encrypted storage | **Not built** — documents are written to the filesystem unencrypted |
| Audit log for sensitive actions | **Met** — all 19 routers emit audit events |
| Configurable data retention | **Not built** — blocked on the KVKK review |
| Secrets outside source code | **Met** — environment variables only; production validator rejects dev defaults |
| AI context limited to permitted matter data | **Met** — RLS scopes all queries by `firm_id` |
| Client portal exposes only approved fields | **Met**, with tests |
| 99.5% availability | **Not measured** — no deployment monitoring or health check SLA |
| Turkish first, English for foreign clients | **Met** — UI is Turkish, AI drafting does both |
| Dates show timezone and locale explicitly | **Partial** — ISO dates are unambiguous; no timezone is displayed |
| Structured logs, error tracking, queue metrics, token metrics | **Partial** — Python logging throughout; no structured log aggregation or token metrics dashboard |
| Keyboard-accessible core flows, contrast, form labels, non-colour status | **Partial** — aria-labels on nav links, form labels, text status tags; no formal accessibility audit |
