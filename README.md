# PatentFlow TR

AI-assisted platform for Turkish patent operations (OCR/extraction of official
correspondence, deadline tracking, AI-drafted responses).

Status: **MVP implemented**. Backend (FastAPI + Postgres + Procrastinate)
and frontend (React 19 + Vite + Tailwind v4) are in place against approved
specs 001–016 and 018 (spec 017, .ics calendar export, is still Draft). See
[docs/architecture](docs/architecture/hardened-architecture.md) for the target
architecture and [`docs/specs/`](docs/specs/README.md) for what each feature
covers.

## What PatentFlow TR is, by audience

PatentFlow TR is a browser-based, AI-assisted operations workspace for
Turkish patent teams. It is **not** an official filing portal — it prepares
and tracks actions around your existing stack (Marksoft, EPATS, email, PDFs),
with a human-in-the-loop rule on every AI output. What you get out of it
depends on who you are.

### For customers (clients of the IP firm)

You are an external client who wants visibility into your patent portfolio
without chasing your attorney by email. PatentFlow gives you a controlled
window into the firm's work on your behalf.

- **Portfolio view** — see the status of your matters in one place
  (Phase 4 / spec 07). The portal exposes only what the firm has explicitly
  approved for sharing.
- **Action requests** — when the firm needs a decision or signature from
  you, it arrives as an action request you can approve or reject in-app.
- **Document sharing** — approved documents are shared with you; the
  firm's internal, privileged notes are never exposed.
- **Deadlines shared with you** — only deadlines the firm chooses to
  surface reach you, with the source and basis shown.
- **Confidentiality** — your data lives in a Postgres database with
  row-level security scoped per firm (ADR-0004), and the client portal
  only ever shows fields/documents explicitly approved for your role.

What the portal does **not** do: it does not file anything on your behalf,
and it does not give you access to the firm's internal work product or
notes. See [`docs/product/user_roles.md`](docs/product/user_roles.md) for
the Client Admin / Client Viewer distinction.

### For users (firm staff doing the daily work)

You are a patent operations specialist, paralegal, attorney, or partner
inside a Turkish IP firm doing ~40 small tasks a day. PatentFlow is built
around the matter page as the single place to understand status, ingest
official letters, and produce reviewed drafts.

- **Matter cockpit** — every document, draft, deadline, and note belongs
  to a matter (spec 02). One page shows current status and the full
  timeline.
- **Official-letter ingestion** — upload a TÜRKPATENT letter; OCR +
  extraction (spec 03) returns structured matter data, action items, and
  deadline candidates, each linked back to its source.
- **AI Draft Studio** — generate a Turkish petition, client email, or
  response draft from matter context (spec 05). Drafts go
  `pending → ready` and stream their status live over WebSocket (spec 07).
- **Human-in-the-loop** — no AI output can be exported as final without
  explicit human approval. Drafts are source-linked so you can verify
  which document/fact produced each part.
- **Deadline safety** — extracted deadlines are *candidates*. They never
  become live legal deadlines without review; overrides carry a reason
  and create an audit event (Phase 3 target).
- **Turkish practice fit** — Turkish terminology, EPATS context, and local
  workflows are first-class, not a translation afterthought.
- **Fast daily UX** — the dashboard (spec 06) is optimized for the person
  triaging many small tasks, not for periodic reporting.

Role-based access (least privilege by default, matter-level control) is
defined in [`docs/product/user_roles.md`](docs/product/user_roles.md):
Firm Admin, Partner/Senior Attorney, Patent Attorney/Agent, Patent
Operations Specialist (primary MVP user), Paralegal, and Accounting/Admin.

### For admins (firm admins running the platform)

You are responsible for setup, settings, users, templates, integrations,
data retention, and billing inside one firm tenant.

- **Single-tenant-per-firm isolation** — every tenant table is scoped by
  `firm_id` via Postgres row-level security (ADR-0004). This is a
  repo-wide constraint, not a per-feature choice, and it is enforced at
  the query layer.
- **Deployment** — Docker Compose on a single VPS (ADR-0003). One process
  serves both the API and the built frontend (ADR-0006), so there is one
  port to expose and terminate TLS on. See [Deploying](#deploying) below.
- **Production safety rails** — with `ENVIRONMENT=production`, the app
  **refuses to start** while `JWT_SECRET`, `DATABASE_URL`, or
  `OPENROUTER_API_KEY` are still on development defaults. The JWT secret
  signs the token that carries the `firm_id` scoping every tenant query.
- **Secrets** — env vars only, never committed config. Start from
  [`backend/.env.example`](backend/.env.example).
- **Document storage** — uploaded client documents live in
  `backend/var/` (gitignored). It is local-disk today (spec 02), with S3 as
  the documented later path. **Note:** this directory is not yet part of
  any backup routine — see `TODO.md`.
- **Auditability target** — every export and deadline override is meant to
  be audited (permission principles in `user_roles.md`). The audit table is
  not yet implemented; see `TODO.md` under "MVP Build".
- **KVKK / data retention** — backup and retention policy is pending KVKK
  review (`system/security_kvkk.md` is Draft). Do not assume a retention
  policy is in place yet.

## Tech stack

Pinned versions live in [`docs/architecture/versions.md`](docs/architecture/versions.md)
and were checked against live releases, not assumed from training data. The
short version:

| Layer | Choice | Notes |
|---|---|---|
| Backend | **FastAPI** (0.14x), single instance | Horizontal scale deferred until p95/CPU says so |
| Language | **Python 3.13** | Managed with **uv** (`uv.lock` committed; never bare `pip`) |
| Database | **PostgreSQL 18** | RLS keyed on `firm_id` from the first table (ADR-0004) |
| ORM / migrations | **SQLAlchemy 2.x** + **Alembic** | |
| Task queue | **Procrastinate** (Postgres-backed) | No Redis yet — ADR-0002 |
| Auth | **PyJWT** + **bcrypt**, JWT local MVP | Token carries the `firm_id` scoping every tenant query |
| AI / OCR | **Qwen3.5-9B via OpenRouter**, single provider | Offline fallback gated behind ADR-0001/ADR-0006 |
| Frontend | **React 19** + **Vite 8** + **Tailwind v4** | SPA served from the backend under `/app` (ADR-0006) |
| Language / types | **TypeScript 7.0** | Native Go compiler; see the TS7 caveat in `versions.md` |
| Lint / format | **Biome** | Chosen over ESLint to sidestep the TS7 compiler-API gap |
| Node tooling | **Node 24** + **pnpm 11.18** (`pnpm-lock.yaml` committed; never `npm`/`yarn`) | |
| Tests | `pytest` (backend) · `node --test` (frontend, no framework) | Integration tests `DELETE` tenant tables — see [Running it](#running-it) |
| Deployment | **Docker Compose on a single VPS** | One process serves API + built SPA — ADR-0003 / ADR-0006 |

Package managers are fixed, not a per-task choice — see `CLAUDE.md`.

## System architecture (MVP-scoped)

The full target architecture is in
[`docs/architecture/hardened-architecture.md`](docs/architecture/hardened-architecture.md).
It is deliberately scoped to what is funded and validated now, not aspirational —
a junior picking up week-2 work should not be building toward a Kubernetes
cluster that isn't needed.

```
┌─────────────────────────────────────────────────────────────────┐
│  Browser  →  /app  (built React SPA served by FastAPI, ADR-0006) │
│              same-origin: Vite proxies API paths to :8000 in dev │
└─────────────────────────────────────────────────────────────────┘
                              │ HTTPS (one port)
┌─────────────────────────────▼────────────────────────────────────┐
│  FastAPI (single instance)                                       │
│   auth · matter/file CRUD · OCR pipeline · extraction/deadlines  │
│   AI draft generation · reports · client portal                  │
│   Every tenant query scoped by firm_id via Postgres RLS (0004)   │
└──────┬──────────────────────────────────────┬────────────────────┘
       │ SQLAlchemy 2 / Alembic               │ Procrastinate jobs
┌──────▼───────────────────┐    ┌─────────────▼─────────────────────┐
│  PostgreSQL 18           │    │  Worker (Procrastinate, Pg-backed) │
│   RLS per firm_id        │◄───│   OCR · extraction · AI draft gen  │
│   + client-portal RLS    │    └─────────────┬─────────────────────┘
│   (ADR-0007)             │                  │ httpx
└──────────────────────────┘    ┌──────────────▼────────────────────┐
                                 │  OpenRouter (Qwen3.5-9B)          │
                                 │  local-disk Storage interface     │
                                 │  (S3 swap later, same interface) │
                                 └──────────────────────────────────┘
```

**Non-negotiable from day one** (not phased in later): tenant isolation via
RLS, storage behind an interface, audit log, file-upload validation, CI on
every push, and a restore drill the week a real DB goes live.

**Explicitly not in the MVP:** fine-tuning, billing, i18n, multi-region,
direct Marksoft integration (CSV import first — ADR-003). Each gets a spec
the day there's a validated need, not on a week number.

## How this repo works

We build spec-first: nothing gets coded without an approved spec, and no
irreversible/infra decision gets made without an ADR. This exists specifically
because tasks get handed to juniors (human or AI) who weren't in the room when
the decision was made — the spec and the ADR are how they get full context
without asking.

- [`docs/specs/`](docs/specs/README.md) — one file per feature, written and
  approved *before* implementation starts
- [`docs/adr/`](docs/adr/README.md) — why we chose X over Y, and the trigger
  for revisiting it
- [`docs/architecture/`](docs/architecture/hardened-architecture.md) — current
  target architecture, scoped to what's actually funded/validated right now
  (pinned versions in [`versions.md`](docs/architecture/versions.md))
- [`docs/solid-guide.md`](docs/solid-guide.md) — SOLID principles applied to
  this stack, with the specific mistakes juniors make against each one
- [`CONTRIBUTING.md`](CONTRIBUTING.md) — the actual workflow: pick a spec,
  branch, implement, PR checklist

### Spec index

One file per feature, `NNN` numbered globally across `docs/specs/`. `system/`
holds cross-cutting reference design (not build contracts).

| # | Spec | Module |
|---|---|---|
| 001 | [Auth (JWT, local MVP)](docs/specs/01-foundation/001-auth.md) | foundation |
| 002 | [Document/PatentFile CRUD + Storage interface](docs/specs/02-matters/002-document-crud-storage.md) | matters |
| 003 | [OCR pipeline (Qwen3.5-9B via OpenRouter)](docs/specs/03-documents/003-ocr-pipeline.md) | documents |
| 004 | [Extraction parsing + deadline creation](docs/specs/04-deadlines/004-extraction-deadlines.md) | deadlines |
| 005 | [AI draft generation](docs/specs/05-ai-drafts/005-ai-drafts.md) | ai-drafts |
| 006 | [Frontend shell (auth + layout)](docs/specs/06-frontend/006-frontend-shell.md) | frontend |
| 007 | [Frontend workflows (dashboard, upload, file detail, drafts)](docs/specs/06-frontend/007-frontend-workflows.md) | frontend |
| 008 | [Frontend brand restyle (reference design)](docs/specs/06-frontend/008-frontend-brand-restyle.md) | frontend |
| 009 | [Süreler view, matter search/filter, compact layout](docs/specs/06-frontend/009-deadlines-view-and-matter-search.md) | frontend |
| 010 | [Müvekkil Portalı (client portal)](docs/specs/07-client-portal/010-client-portal.md) | client-portal |
| 011 | [Change own password](docs/specs/01-foundation/011-change-password.md) | foundation |
| 012 | [Change-password UI](docs/specs/06-frontend/012-change-password-ui.md) | frontend |
| 013 | [Manual deadline entry and editing](docs/specs/04-deadlines/013-manual-deadlines.md) | deadlines |
| 014 | [Audit log](docs/specs/01-foundation/014-audit-logs.md) | foundation |
| 015 | [CSV import of patent matters](docs/specs/02-matters/015-csv-import.md) | matters |
| 016 | [Draft review workflow](docs/specs/05-ai-drafts/016-draft-review-workflow.md) | ai-drafts |
| 017 | [.ics calendar export](docs/specs/04-deadlines/017-ics-calendar-export.md) | deadlines |
| 018 | [Reports dashboard](docs/specs/08-reporting/018-reports-dashboard.md) | reporting |
| 019 | [ETEBS tebliğ auto-ingest](docs/specs/09-integrations/019-etebs-teblig-ingest.md) | integrations |
| 022 | [In-app deadline urgency alerts](docs/specs/04-deadlines/022-in-app-deadline-urgency-alerts.md) | deadlines |
| 023 | [Deadline rule library, explainability, review queue](docs/specs/04-deadlines/023-deadline-rule-library.md) | deadlines |

Cross-cutting (`docs/specs/system/`): system overview, architecture, data
model, integration strategy, NFRs, AI governance, security/KVKK.

### ADR index

Two numbering styles coexist — the `NNNN-` series (current) and the older
`ADR-NNN` series (carried over from the merged spec repo, ADR-0005).

| # | Decision |
|---|---|
| [0000](docs/adr/0000-record-architecture-decisions.md) | Record architecture decisions |
| [0001](docs/adr/0001-ocr-vlm-model-selection.md) | OCR/VLM model selection |
| [0002](docs/adr/0002-task-queue-procrastinate.md) | Task queue: Procrastinate |
| [0003](docs/adr/0003-mvp-deployment-vps-not-k8s.md) | MVP deployment: VPS, not Kubernetes |
| [0004](docs/adr/0004-tenant-isolation-row-level-security.md) | Tenant isolation via Postgres RLS |
| [0005](docs/adr/0005-merge-spec-repo-into-implementation.md) | Merge spec repo into the implementation repo |
| [0006](docs/adr/0006-serve-spa-from-backend.md) | Serve the SPA from the backend, under `/app` |
| [0007](docs/adr/0007-client-portal-access-second-rls-dimension.md) | Client portal access as a second RLS dimension |
| [ADR-001](docs/adr/ADR-001-modular-monolith.md) | Start with a modular monolith |
| [ADR-002](docs/adr/ADR-002-human-review-for-ai.md) | AI outputs require human review |
| [ADR-003](docs/adr/ADR-003-csv-import-before-direct-marksoft-integration.md) | CSV import before direct Marksoft integration |
| [ADR-004](docs/adr/ADR-004-server-rendered-python-stack.md) | Server-rendered Python stack for the MVP |
| [ADR-005](docs/adr/ADR-005-deadline-rules-as-reviewable-data.md) | Deadline rules are reviewable data; unverified rules force review |
| [ADR-006](docs/adr/ADR-006-ai-provider-and-offline-fallback.md) | AI provider with per-workspace kill switch and offline fallback |

## Layout

```
backend/    FastAPI service — auth, file CRUD, OCR pipeline, extraction,
            deadlines, AI drafts, audit log, CSV import, client portal,
            reports (specs 001–005, 011, 013–016, 018)
frontend/   React app — auth shell, dashboard, deadlines view, file detail
            with live WebSocket status flips, drafts, audit, client portal,
            reports, settings (specs 006–012, 018)
docs/       specs, ADRs, architecture, process
```

## Running it

Prerequisites: Docker (for Postgres), [uv](https://docs.astral.sh/uv/), and
pnpm. Package managers are fixed — see `CLAUDE.md`.

```bash
./run_dev.sh    # Postgres + migrations + API + Vite + worker
```

Then open **http://localhost:5173/app/**. Vite proxies the API paths to the
backend on :8000, so the frontend talks to it same-origin exactly as it does
in production (ADR-0006).

```bash
cd backend  && uv run pytest     # unit tests
cd frontend && pnpm test         # node --test, no framework dependency
cd frontend && pnpm build        # tsc --noEmit + vite build
```

The integration tests (`backend/tests/integration/`) `DELETE` every tenant
table, so they **skip by default** — pointed at the default `DATABASE_URL` they
would wipe the database `run_dev.sh` just set up, and the symptom is a login
that mysteriously stops working. Run them against a database you can afford to
lose:

```bash
cd backend && PATENTFLOW_ALLOW_DB_WIPE=1 uv run pytest
```

CI sets that flag against a throwaway service container, so the full suite
always runs there.

## Deploying

Docker Compose on a single VPS, per
[ADR-0003](docs/adr/0003-mvp-deployment-vps-not-k8s.md). One process serves
both the API and the built frontend ([ADR-0006](docs/adr/0006-serve-spa-from-backend.md)),
so there is one port to expose and terminate TLS on.

1. Copy [`backend/.env.example`](backend/.env.example) to `backend/.env` and
   fill in every value. `ENVIRONMENT=production` makes the app **refuse to
   start** while any of `JWT_SECRET`, `DATABASE_URL`, or `OPENROUTER_API_KEY`
   is still on its development default — the JWT secret especially, since it
   is committed to this repo and the `firm_id` that scopes every tenant query
   comes from the token it signs.
2. `./run_prod.sh` — builds the frontend, runs migrations, starts the API on
   :8000 and the worker. `./run_prod.sh --check` reports what's up.

The app is then at `/app`; the API keeps the root paths. Uploaded documents
live in `backend/var/` (gitignored — it's client data) and are not yet part
of any backup routine.
