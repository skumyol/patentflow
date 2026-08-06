# 0006 — Serve the SPA from the backend, under `/app`

Status: Accepted

## Context

Nothing serves the frontend. `run_prod.sh` starts Postgres, the API, and the
worker; `frontend/dist/` is built but never handed to a browser. The app is
therefore not releasable, regardless of feature completeness.

Two constraints shape the fix:

- ADR-0003 fixes the deployment shape at Docker Compose on a single VPS,
  "one backend container, one Postgres, one worker process". Adding a second
  web-serving container cuts against that for no gain at current scale.
- The API paths are fixed by spec 002 at the URL root (`GET /files`,
  `GET /files/{id}`), and the SPA's client-side routes are fixed by spec 007
  at the root too (`/dashboard`, `/files/:id`). Served from one origin at the
  root, `/files/{id}` is ambiguous: the API route matches first, so a browser
  deep-link to a patent file returns JSON instead of the app.

So same-origin serving needs *one* of the two path sets to move. Moving the
API under `/api` changes an interface four specs and the whole frontend
depend on. Moving the SPA under a prefix changes a deployment detail.

## Decision

FastAPI serves the built SPA from `/app` (`/app/assets/*` for hashed build
output, everything else under `/app` falls back to `index.html` for
client-side routing). The API keeps the root paths the specs define.

The root URL `/` serves the **public landing page** — a plain HTML/CSS
marketing page shipped as source under `landing/` (no build step), with its
`styles.css` and `assets/` served from the same root namespace. The landing
page's "Giriş yap" link points to `/app/`. When the `landing/` directory is
absent (e.g. a backend-only checkout), `/` falls back to redirecting to
`/app/`.

Frontend and API are then same-origin, so the API base URL becomes relative
and CORS is no longer needed — in development Vite proxies the API paths to
`localhost:8000`, so dev and prod resolve URLs identically.

## Alternatives considered

- **Second container (nginx/Caddy) serving `dist`** — rejected: a new service
  and a new config language to own, against ADR-0003's one-container shape,
  to serve a few hundred KB of static files a process we already run can
  serve.
- **Move the API under `/api`** — rejected: it's the interface specs 002–005
  and the entire frontend are written against. Changing a published interface
  to avoid changing a deployment detail is the wrong trade.
- **Keep two origins (SPA on :3000, API on :8000) with CORS** — rejected: two
  processes, two ports to expose and TLS-terminate on the VPS, and a CORS
  allowlist that has to be kept in sync with every deployed hostname. The
  current hardcoded `localhost` allowlist is exactly that bug already.
- **Serve the SPA at the root and special-case `/files/{id}` by `Accept`
  header** — rejected: content negotiation deciding whether a URL is an API
  or a page is precisely the cleverness someone has to decode at 3am.

## Consequences

Easier: one process, one port, one origin. No CORS config, no per-environment
API base URL, no allowlist to update per deployed hostname. TLS terminates in
one place on the VPS.

Harder: the SPA lives under `/app`, so user-facing URLs carry the prefix
(`/app/dashboard`, not `/dashboard`) — spec 007's route paths are now relative
to that prefix. The API process now also serves static files, so a frontend
release requires a `pnpm build` before restart (wired into `run_prod.sh`).

Locks in: the root URL namespace belongs to the API. Any future frontend route
must live under `/app`. The public landing page is the one exception: it is
static content (no client-side routing, no API surface) served at `/`, and it
links *into* `/app/` rather than sharing the SPA's router.

## Revisit trigger

Move static serving out to a CDN or a dedicated web server when either static
asset traffic measurably competes with API latency on the same process, or a
second frontend (client portal, admin) needs to be served from the same host —
at which point the prefix split already done here is what makes that cheap.
