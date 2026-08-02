# 006 — Frontend shell (auth + layout)

Status: Approved

## Problem

An authenticated app shell to build the actual workflows (007) inside.

## Non-goals

- i18n / multi-language — Phase 3 in the hardened architecture, no evidence
  of demand yet.
- Client portal / separate subdomain — not funded, no second audience yet.
- A design system beyond Tailwind v4 + a handful of components — no
  component library dependency beyond what's needed to ship the actual
  screens in 007.

## Interface / contract

- Vite + React 19 + TypeScript 7 + Tailwind v4, package-managed with pnpm
  (per `docs/architecture/versions.md`).
- Routes: `/login`, `/dashboard`, `/files/:id`. `react-router` for routing —
  standard library choice, no ADR.
- `AuthContext`: `{user, login(email, password), logout()}`, token in
  `localStorage`, attached as `Authorization: Bearer <token>` by a thin
  `apiClient` wrapper around `fetch`.
- `apiClient` on a `401` response clears the token and redirects to
  `/login` — one place this happens, not per-call handling.
- Lint/format: Biome (sidesteps the TypeScript 7 / `typescript-eslint` API
  gap noted in `versions.md` — one tool, no compatibility question to track).

## Acceptance criteria

- [ ] Visiting `/dashboard` or `/files/:id` without a token redirects to
      `/login`
- [ ] Successful login stores the token, populates `AuthContext`, redirects
      to `/dashboard`
- [ ] Any `401` from the API clears auth state and redirects to `/login`
- [ ] `pnpm build` and `tsc --noEmit` pass clean

## Test plan

No component-test framework for MVP (Vitest/RTL would be reasonable to add
the day a component's logic is complex enough to justify it — not yet).
The check here is `tsc --noEmit` + `pnpm build` passing, plus manual
verification of the redirect behaviors against the running dev server.

## New dependencies / infra

`react-router`, `biome` (dev dependency). Normal library choices.

## Open questions

None currently.
