# Non-Functional Requirements

Status: Draft  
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
