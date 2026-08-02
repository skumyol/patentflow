# frontend

Empty until the first approved spec lands (see `docs/specs/`). Expected
stack: React, TypeScript, Vite — see
`docs/architecture/hardened-architecture.md`.

Package manager: **pnpm**, not npm/yarn — commit `pnpm-lock.yaml`.
TypeScript 7 has a real caveat around `typescript-eslint` and Biome; read
`docs/architecture/versions.md` before choosing the lint setup, don't
default to whatever a tutorial uses.

Do not scaffold this ahead of the first spec — build what the spec actually
needs.
