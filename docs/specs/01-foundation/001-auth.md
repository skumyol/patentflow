# 001 — Auth (JWT, local MVP)

Status: Approved

## Problem

Requests need to identify a user and their firm so data can be scoped
(RLS needs `app.firm_id` set per request — [ADR-0004](../adr/0004-tenant-isolation-row-level-security.md)).

## Non-goals

- Cognito/SSO — that's an AWS-production concern, not MVP (local VPS deploy
  per [ADR-0003](../adr/0003-mvp-deployment-vps-not-k8s.md)).
- Password reset, MFA, invite-based multi-user-per-firm flows. One pilot
  firm, a handful of users signing up directly is enough for MVP.
- Role-based permissions beyond "member" — every user in a firm sees that
  firm's data. Per-user restriction within a firm is not a validated need yet.

## Interface / contract

- `POST /auth/register {email, password, firm_name}` — creates a `firms` row
  if `firm_name` is new for this email domain... no: keep it simple, no
  domain matching. First call with a given `firm_name` creates the firm;
  subsequent registrations must reference an existing `firm_name` exactly, or
  fail with a clear "firm exists, contact your firm's user for access"
  message (no invite flow — good enough for one pilot firm this size).
  Returns `{access_token}`.
- `POST /auth/login {email, password}` → `{access_token}` (401 on bad creds).
- `GET /auth/me` → `{user_id, email, firm_id, firm_name}`, requires bearer
  token.
- JWT payload: `{sub: user_id, firm_id, exp}`. `get_current_user` FastAPI
  dependency validates the token, loads the user, and issues
  `SET LOCAL app.firm_id = '<firm_id>'` on the request's DB transaction
  before any query runs — this is what makes RLS actually scope the request.
- Passwords hashed with `bcrypt` (via the `bcrypt` package directly — no
  need for `passlib`'s abstraction over one algorithm). JWT via `pyjwt`.

## Acceptance criteria

- [x] Register creates firm (if new) + user, returns a working token
- [x] Second registration against an existing `firm_name` with a new email
      succeeds and joins that firm; wrong password on existing email fails
- [x] Login rejects wrong password / unknown email with 401, no user
      enumeration detail in the error message
- [x] `GET /auth/me` requires a valid token; expired/invalid token → 401
- [x] Every authenticated request sets `app.firm_id` before touching the DB

## Test plan

`tests/unit/test_auth.py`: register happy path, register-into-existing-firm,
duplicate email rejected, login success/failure, `/me` requires auth,
expired token rejected. The cross-tenant RLS proof itself lives in the
document-CRUD spec's tests (needs a real tenant-scoped table to prove
against).

## New dependencies / infra

`bcrypt`, `pyjwt`, `python-multipart` (needed later for file upload, adding
here since it's part of the same FastAPI app setup). Normal library choices,
no ADR needed.

## Open questions

None currently — flag here if implementation surfaces one.
