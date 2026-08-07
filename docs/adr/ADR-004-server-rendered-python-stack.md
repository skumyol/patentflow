# ADR-004: Server-Rendered Python Stack for the MVP

Date: 2026-08-02
Status: **Superseded** — patentflow built a React SPA served from the
backend instead (see [ADR-0006](0006-serve-spa-from-backend.md)). This ADR
is kept for provenance: it records the decision the spec repo's prototype
made, which patentflow later reversed.

## Context

`specs/system/architecture.md` recommended React/Next.js on the frontend and FastAPI or
NestJS on the backend, and left the choice open. Every MVP screen in
`prototypes/screen_specs/` is a form over matter data guarded by a permission check and an
audit event. There is no second API consumer: no mobile app, no partner integration, no
public API.

## Decision

Build the MVP as a single Python service: FastAPI + SQLAlchemy 2 + server-rendered Jinja2
templates, with SQLite for local development and PostgreSQL in any shared deployment
(one `PATENTFLOW_DB_URL` change).

## Consequences

Positive:

- The permission check, the query, and the render live in one function. "Internal notes
  never reach the client portal" is a query-level guarantee rather than a rule the frontend
  has to remember.
- No API/client contract to keep in sync, no build step, no client state cache that can go
  stale against the database.
- The whole app runs with `uvicorn app.main:app` and no external services.

Negative:

- No rich client-side interactivity. Streaming AI output and inline PDF annotation will
  need JavaScript, and are the expected triggers for revisiting this.
- A future separate frontend will need a JSON API layer; today's handlers return HTML.

## Alternatives considered

- **Next.js + FastAPI as specified.** Rejected for the MVP: two deployables and a
  duplicated permission model for zero screens that need client-side state.
- **NestJS.** Rejected — the document parsing and AI orchestration work is Python-shaped.

## Why patentflow reversed this

patentflow shipped a React 19 + Vite + Tailwind v4 SPA served from the
FastAPI backend (ADR-0006). The reversal happened because the frontend
needed richer client-side interactivity (draft review workflows, WebSocket
status updates, file upload progress) than server-rendered HTML could
provide without sprinkling JavaScript back in anyway. The permission-model
guarantee was preserved by keeping RLS at the database level (ADR-0004)
rather than relying on server-side rendering for isolation.
