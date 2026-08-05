# 0004 — Tenant isolation via Postgres Row-Level Security

Status: Accepted

## Context

This system holds unfiled patent applications and legal correspondence for
multiple law firms. Every tenant-scoped table has a `firm_id` column, but a
column alone doesn't stop a missing `WHERE firm_id = ?` from leaking one
firm's documents to another. Relying purely on every repository method
remembering to filter is exactly the kind of mistake a junior (or a rushed
senior) will eventually make — and the failure mode is the worst one this
product can have: a cross-client confidentiality breach.

## Decision

Enforce tenant isolation at the **database layer** with Postgres Row-Level
Security: a policy on every tenant-scoped table restricting rows to
`current_setting('app.firm_id')`, set once per request/connection. Missing
the app-level filter becomes a permission error (zero rows / denied), not a
silent cross-tenant read.

## Alternatives considered

- App-level discipline only (a base repository class that mandates
  `firm_id`) — rejected as the *sole* mechanism: it's a convention, not a
  guarantee, and this is the one place in the system where "we were
  careful" isn't an acceptable answer. Can still be layered on top of RLS
  for defense in depth, but RLS is the actual guarantee.
- Separate database/schema per tenant — rejected for MVP: heavy operational
  overhead (migrations × N tenants) for a problem RLS solves at the row
  level.

## Consequences

One migration sets this up; after that, forgetting `firm_id` in a query
fails safe instead of leaking data. Requires setting `app.firm_id` on every
request (a single piece of middleware) — if that's ever skipped, RLS denies
everything rather than allowing everything, which is the direction we want
mistakes to fail in.

**Background tasks (Procrastinate) have no request/JWT to derive
`app.firm_id` from.** Every task touching a tenant-scoped table must take
`firm_id` as an explicit argument (passed by whatever enqueued it, which
does have it) and `SET LOCAL app.firm_id` itself as its first action. This
isn't optional or task-specific — it's a direct consequence of choosing
RLS, so it applies to every future task the same way. See
`docs/specs/003-ocr-pipeline.md` and `005-ai-drafts.md` for the concrete
pattern.

**Postgres superusers (and, per-table, the table owner unless `FORCE ROW
LEVEL SECURITY` is set) bypass RLS unconditionally — this is not a bug,
it's documented Postgres behavior, and it will silently defeat this entire
ADR if the app connects as one.** This actually happened during
implementation: the docker-compose bootstrap role (`patentflow`, created
via `POSTGRES_USER`) is a cluster superuser, so the app's first attempt at
RLS was invisibly a no-op — every row was visible regardless of policy,
until `tests/integration/test_tenant_isolation.py` caught it. The fix
(migration `5b27b14f76d3`): a second, non-superuser role (`patentflow_app`)
that the app and Procrastinate tasks connect as for all tenant-scoped
queries; only Alembic migrations use the superuser role. **Any new
deployment environment must confirm the app's runtime DB role is not a
superuser and does not own the tables it queries** — this is easy to get
wrong again in a new environment (e.g. a managed Postgres host that hands
you one superuser credential by default) and the failure mode is silent,
not an error.

## Revisit trigger

None expected — this is a floor, not a scaling decision. Revisit only if a
future requirement needs per-tenant physical data residency (separate DB per
firm), which is a much bigger ask than anything currently in scope.
