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
