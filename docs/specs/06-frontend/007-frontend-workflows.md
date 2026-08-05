# 007 — Frontend workflows (dashboard, upload, file detail, drafts)

Status: Approved

## Problem

The actual screens: see your files, upload a document, watch it get
processed, see extracted deadlines, request and read an AI draft.

## Non-goals

- Rich-text draft editing — MVP shows the draft read-only with a copy
  button. Editing in-app is a fast-follow once someone's actually used the
  read-only version and asked for it.
- Search/filtering beyond a plain list — no evidence yet that the file
  count justifies it.

## Interface / contract

The SPA is served by the backend under `/app` (ADR-0006), so the client-side
route paths below are relative to that prefix — `/dashboard` is reached at
`/app/dashboard`. The API paths are unchanged and stay at the URL root.

- **Dashboard** (`/dashboard`): lists `GET /files`, "New file" action,
  upload entry point per file.
- **Upload**: `POST /files/{id}/documents`, then the page opens (or reuses)
  a WebSocket connection and listens for `document_processed` for that
  document id to flip its status live, without a page refresh.
- **File detail** (`/files/:id`): shows documents + their `processed_status`,
  extracted fields, deadlines, and an "Generate draft" action per
  `template_name` that calls the draft-generation endpoint and listens for
  `draft_ready` over the same WebSocket.
- WebSocket: one connection per authenticated session (FastAPI's native
  `WebSocket` support — no Socket.io/Redis pub-sub; single backend instance
  at MVP scale per `docs/architecture/hardened-architecture.md`, so there's
  no cross-instance fan-out problem to solve yet).

## Acceptance criteria

- [x] Uploading a document shows it as `pending`, then flips to
      `processed`/`failed` live when the backend task finishes — no manual
      refresh needed
- [x] Deadlines appear on the file detail page once extraction creates them
- [x] Requesting a draft shows a pending state, then the draft text once
      `draft_ready` fires
- [x] Failed OCR shows a visible failed state, not a silently stuck
      "pending" forever

## Test plan

This is real end-to-end behavior spanning two Procrastinate tasks and a
WebSocket — meaningfully mocking it buys little for an MVP. Coverage here is
**manual verification against the running local stack**, documented as
concrete steps in the root README (upload a real file, watch it process,
generate a draft). Stated explicitly rather than pretending automated
coverage exists where it doesn't.

## New dependencies / infra

None beyond what 006 already added.

## Open questions

None currently.
