# 011 — Change own password

Status: Approved

## Problem

Spec 010's client portal ships with staff-created client accounts: an admin
sets an initial password and communicates it out of band, and the client is
expected to rotate it. There is no endpoint to do that rotation — for a
client *or* a staff user. Today a password is set once (at register or
`POST /clients`) and immutable for the life of the account.

Spec 010's own Open Questions flagged this: "Password delivery for
staff-created client accounts is out of scope... Needs resolving before this
is customer-facing." This spec is that resolution for the rotation half.

## Non-goals

- **No forgot-password / email-based reset.** No mail infrastructure exists
  (spec 010 non-goal). A "forgot my password" flow needs an email-verified
  token, which needs outbound email, which is its own spec. Out of scope here.
- **No admin-reset of another user's password.** Staff already create client
  accounts with an initial password via `POST /clients`; if a client forgets
  theirs before (or after) rotating, recovery is out of band until a
  reset/forgot spec exists. Adding a staff-reset endpoint here would sneak in
  an admin privilege without a spec for its abuse surface.
- **No password complexity rules.** The existing auth paths (`/auth/register`,
  `POST /clients`) enforce none — `password: str`, no `min_length`. This spec
  matches that; introducing rules here would make change-password stricter
  than create, which reads as a bug. A password-policy spec is separate.
- **No rate limiting.** No throttling infra is in place anywhere in the app.
  Adding it for this one endpoint would be an island. Note as an open
  question; do not build it here.
- **No token revocation / re-issuance on change.** The existing JWT has no
  revocation list (spec 001 non-goal). A password change does not invalidate
  outstanding tokens — they expire on their own (`jwt_expire_minutes`).
  Acceptable for the same threat model spec 001 already accepted.
- **No role restriction.** Both `staff` and `client` can change their own
  password. There is no reason a client should be able to but staff not, and
  gating it would add a role check with no threat it answers.

## Interface / contract

```
POST /auth/change-password  (any authenticated user) -> 204 No Content
  body: { current_password: str, new_password: str }
```

- Requires `current_password` — proving possession of the existing password,
  not just a valid bearer token. Without this, a leaked token (which is the
  realistic threat for a JWT-with-no-revocation system) becomes permanent
  account takeover; with it, the attacker still needs the password.
- 401 `"E-posta veya şifre hatalı."` when `current_password` is wrong — the
  *same* message and status as `/auth/login`, deliberately, so this endpoint
  does not become a password oracle that distinguishes "wrong password" from
  "no token".
- 400 `"Yeni şifre mevcut şifreyle aynı olamaz."` when `new_password` equals
  `current_password`. A no-op change that succeeds silently is a foot-gun
  for a user who thinks they rotated.
- `new_password` is hashed with the existing `hash_password` (bcrypt); the
  `users.password_hash` column is updated in place. No new columns, no
  migration, no new tables.
- Reads and writes `users` — already covered by the ADR-0004 firm RLS policy
  and unaffected by the ADR-0007 client policy (a client's own `users` row is
  visible to them under the existing policy; the write here is to `self`).

### Schemas

```python
class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str
```

No response body (204). No `response_model`.

## Acceptance criteria

- [x] An authenticated user posting the correct `current_password` and a
      different `new_password` can subsequently log in with the new password
      and *not* with the old
- [x] Wrong `current_password` → 401 with the login message, not 400/403, and
      the stored hash is unchanged (the password did not rotate)
- [x] `new_password == current_password` → 400 with the same-password message,
      and the stored hash is unchanged
- [x] No bearer token → 401 (the route is authenticated)
- [x] Both a `staff` and a `client` user can change their own password; a
      client cannot change anyone else's (no body field exposes another user)
- [x] All 001–010 acceptance criteria still hold

## Test plan

`tests/integration/test_change_password.py`, under the existing
`requires_disposable_db` guard, seeding one firm with a staff user and a
client user:

- happy path: staff changes password, old password fails `/auth/login`,
  new password succeeds
- wrong current password → 401, login with the original password still works
  (proving the hash was not touched)
- same password → 400, login with the original password still works
- no token → 401
- a client user changes their own password (proves the route is not
  staff-gated); the client can then log in with the new password
- a second user's password is unaffected (no cross-user write path exists,
  but assert it to pin the behaviour)

The "stored hash is unchanged on failure" assertions go through the admin
engine (the test reads `users.password_hash` directly), not through the
route — the claim is that a failed change is a no-op at the DB level, not
just that the route returned an error.

## New dependencies / infra

None. Uses existing `bcrypt`, `get_current_user`, `hash_password`,
`verify_password`. No migration.

## Open questions

1. **Rate limiting.** A change-password endpoint is a natural brute-force
   target for `current_password`. No throttling exists anywhere in the app
   yet. For the pilot firm this is acceptable (one firm, known users); before
   this is exposed to more firms, a throttling spec is needed. Flagged, not
   built here.
2. **Password policy.** No minimum length or complexity anywhere. If/when a
   policy is added, it should apply to register, client-create, *and*
   change-password together — not bolted onto this endpoint alone.
