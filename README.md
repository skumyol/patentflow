# PatentFlow TR

AI-assisted platform for Turkish patent operations (OCR/extraction of official
correspondence, deadline tracking, AI-drafted responses).

Status: **MVP implemented**. Backend (FastAPI + Postgres + Procrastinate)
and frontend (React 19 + Vite + Tailwind v4) are in place against approved
specs 001–008. See [docs/architecture](docs/architecture/hardened-architecture.md)
for the target architecture and [`docs/specs/`](docs/specs/README.md) for
what each feature covers.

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

## Layout

```
backend/    FastAPI service — auth, file CRUD, OCR pipeline, extraction,
            deadline creation, AI draft generation (specs 001–005)
frontend/   React app — auth shell, dashboard, file detail with live
            WebSocket status flips, drafts (specs 006–008)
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
