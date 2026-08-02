# CLAUDE.md

Guidance for Claude Code (or any agent, junior or senior) working in this repo.

## Non-negotiable workflow

1. **No code without an approved spec.** Find it in `docs/specs/`. If the task
   you were given has no spec, write one from `docs/specs/template.md`, flag it
   for approval, and stop — do not start implementing against an unapproved
   spec. This is the single biggest source of wasted junior work: building the
   wrong thing correctly.
2. **No new dependency, service, or infra choice without an ADR.** Check
   `docs/adr/` first — the decision may already be made (and the "why" is more
   useful than the "what"). If you're about to add a library, a queue, a
   database, or change deployment shape, write the ADR *before* the code, using
   `docs/adr/template.md`.
3. **Follow the spec's interface exactly.** If implementing it reveals the
   interface is wrong, stop and update the spec first — don't quietly diverge.
   A silent deviation is invisible to whoever reviews the PR against the spec.
4. Read [`docs/solid-guide.md`](docs/solid-guide.md) before writing a new
   class/module. It lists the specific mistakes to avoid per principle, not
   just the theory.

## Repo layout

```
backend/    FastAPI service
frontend/   React app
docs/
  specs/    feature specs — one file per feature, grouped into module subfolders
  adr/      architecture decision records
  architecture/  current target architecture (MVP-scoped, not aspirational)
  product/  product brief, user roles, glossary
  engineering/  service boundaries, API guidelines, UI architecture
  research/ prototypes/  backlog/  design/
```

Specs live in `docs/specs/NN-module/NNN-short-name.md` (one file per
feature, `NNN` numbered globally). See `docs/specs/README.md`. The spec
repo that preceded this one has been folded in — see
`docs/adr/0005-merge-spec-repo-into-implementation.md`.

## Ground rules that apply regardless of what the spec says

- Every table with tenant data must be reachable only through queries scoped
  by `firm_id` — see `docs/adr/0004-tenant-isolation-row-level-security.md`.
  This is not optional per-feature; it's a repo-wide constraint.
- No secrets in code or committed config. Env vars only, per
  `app/core/settings.py`-equivalent once the backend exists.
- Non-trivial logic (a branch, a loop, a parser, anything touching money or
  auth) ships with at least one runnable test. "I tested it manually" is not
  sufficient for a PR review by someone who wasn't there.
- If a spec's acceptance criteria and what you built disagree, the spec wins —
  fix the code or get the spec changed, don't reinterpret silently.
- Package managers are fixed, not a per-task choice: **uv** for Python
  (`uv add`, `uv run`, commit `uv.lock` — never bare `pip install`), **pnpm**
  for Node (commit `pnpm-lock.yaml` — never `npm install`/`yarn`). See
  `docs/architecture/versions.md` for exact pins and the TypeScript 7 /
  `typescript-eslint` caveat before scaffolding the frontend's lint setup.
