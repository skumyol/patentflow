# backend

Empty until the first approved spec lands (see `docs/specs/`). Expected
stack per the ADRs: FastAPI, Postgres, Procrastinate — see
`docs/architecture/hardened-architecture.md`.

Package manager: **uv**, not pip/poetry. `uv init`, `uv add <pkg>`,
`uv run ...`; commit `uv.lock`. Pin the interpreter with `uv python pin 3.13`
(see `docs/architecture/versions.md` for why 3.13).

Do not scaffold this (project structure, requirements, config) ahead of the
first spec — the spec's interface section is what determines what actually
needs to exist.
