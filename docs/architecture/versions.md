# Runtime & dependency versions

Checked against live releases on 2026-08-02, not assumed from training data.
**Re-verify before the first backend/frontend spec is implemented** if this
file is more than a couple months old — the AI-serving stack (vLLM, model
releases) moves too fast for a pin to stay correct for long.

| Component | Pin | Why this one | Verified |
|---|---|---|---|
| Python | **3.13** | Latest version with full library support — Alembic 1.18.x officially supports 3.10–3.13; 3.14 exists (3.14.3, Feb 2026) but ecosystem support is still catching up. Boring-and-current beats bleeding-edge for a backend this many libraries depend on. | 2026-08-02 |
| Python package manager | **uv** (0.12.x) | Single tool for venv + deps + lockfile + Python version pinning itself — replaces pip/venv/pip-tools/pyenv. `uv.lock` is the committed lockfile; `uv python pin 3.13` pins the interpreter per-repo. | 2026-08-02 |
| PostgreSQL | **18** (18.4) | Current stable, ships a new I/O subsystem with up to 3× read throughput improvements. 19 is still in beta (targeting Sept/Oct 2026) — don't build against a beta. **Gotcha:** the official `postgres:18` Docker image changed its volume convention — mount the volume at `/var/lib/postgresql`, not `/var/lib/postgresql/data` like every pre-18 tutorial shows, or the container refuses to start against an existing volume. | 2026-08-02 |
| Node.js | **24** | Current Active LTS. | 2026-08-02 |
| Node package manager | **pnpm** (11.18.x) | Content-addressable store, strict dependency resolution (no phantom deps from a flat `node_modules`) — the failure mode npm/yarn allow and a junior won't think to check for. Avoid the `12.0.0-beta` line. | 2026-08-02 |
| TypeScript | **7.0** GA | Native Go port of the compiler, ~10x faster full builds/type-checks (shipped July 8, 2026). **Caveat below — read before pinning.** | 2026-08-02 |
| React | **19** (19.2.x) | Current stable; been out well over a year, safe for production. | 2026-08-02 |
| Tailwind CSS | **v4** (4.3.x) | Current major. Config model changed from `tailwind.config.js` to CSS-based `@theme` — don't scaffold from a v3-era tutorial. | 2026-08-02 |
| Vite | **8.2.x** | Current major; native Go-based TS 7 stripping via esbuild (Vite's own build doesn't invoke `tsc`). Pinned in `frontend/package.json`. | 2026-08-02 |
| Qwen3.5-9B | — | Confirmed real and current: Alibaba shipped the Qwen3.5 Small series (0.8B–9B) in March 2026. The original plan's model choice needs no change. | 2026-08-02 |
| vLLM | not pinned | Self-hosted serving is gated behind [ADR-0003](0003-mvp-deployment-vps-not-k8s.md)'s revisit trigger — it's months out and the project ships frequent releases (one was yanked in July 2026 for a tensor-parallelism bug). Pin the latest stable when that spec is actually written. | 2026-08-02 |
| FastAPI | not pinned to a patch | Ships point releases every few weeks. Pinned at `>=0.141.1` in `pyproject.toml` (the 0.14x line) — a hardcoded number in a doc goes stale in a month. | 2026-08-02 |

## TypeScript 7 caveat — don't skip this

TS 7.0 shipped **without a stable programmatic compiler API**. Microsoft says
7.1 will bring one, expected ~October 2026. Until then, tools that inspect
TypeScript's AST/type info for their own logic — notably
**`typescript-eslint`'s type-aware rules**, plus Vue/Svelte/Astro tooling —
can't fully support it yet. Vite's own build (it strips types via esbuild,
doesn't invoke `tsc`) and a plain `tsc --noEmit` type-check are unaffected.

For the frontend, that means one of:
- Pin TypeScript 7.0 for the compiler/type-check step, but hold off enabling
  `typescript-eslint`'s **type-aware** rules until 7.1 ships (non-type-aware
  lint rules work fine now).
- Or use **Biome** instead of ESLint for lint/format — it doesn't depend on
  the TS compiler API at all (separate Rust implementation), so this gap
  doesn't apply. Also one tool instead of ESLint+Prettier. Worth defaulting
  to unless a spec specifically needs an ESLint-only rule.

Whichever we pick, decide it in the first frontend spec, not by whoever
scaffolds first hitting a confusing lint crash and guessing a fix.

## What this changes from the original plan

- Python 3.11 → 3.13 — 3.11 is a 2022 release; no reason to start a new
  project on it.
- PostgreSQL 16 → 18 — two majors behind; the I/O improvements in 18 are
  worth having from day one rather than a later upgrade migration.
- React 18 → 19 — 19 has been stable long enough that starting fresh on 18
  just means an upgrade you'll do anyway, sooner.

Node 22 (used by the existing `tippin-dashboard-app`) is a different, already
-shipped project and isn't affected by this — this table is for PatentFlow's
own stack only.
