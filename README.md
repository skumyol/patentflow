# PatentFlow TR

AI-assisted platform for Turkish patent operations (OCR/extraction of official
correspondence, deadline tracking, AI-drafted responses).

Status: **pre-code**. Folder structure and process docs only — no backend or
frontend exists yet. See [docs/architecture](docs/architecture/hardened-architecture.md)
for what's actually being built first.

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
backend/    FastAPI service (empty until the first spec lands)
frontend/   React app (empty until the first spec lands)
docs/       specs, ADRs, architecture, process
```
