# 012 — Change-password UI

Status: Approved

## Problem

Spec 011 added `POST /auth/change-password`, but no screen reaches it. A
client (or staff user) has no way to rotate their own password from the app —
the endpoint is callable only via raw API. This is the second half of spec
010's password-delivery story: staff set an initial password, the user
changes it themselves, and right now "themselves" means curl.

## Non-goals

- **No forgot-password flow.** Same as spec 011 — no email infrastructure.
  A user who forgot their current password cannot use this screen; recovery
  is out of band until a forgot/reset spec exists.
- **No profile editing.** Name, email, avatar — none of it. This screen is
  password only. A profile/settings page is a separate spec if the product
  needs one.
- **No password-strength meter.** Spec 011 enforces no complexity rules
  (matching register and client-create). A meter here would imply rules the
  backend does not enforce. Add both together in a password-policy spec.
- **No session management UI.** No "log out other sessions," no token list.
  The JWT has no revocation (spec 001 non-goal); a password change does not
  invalidate outstanding tokens. Out of scope here.
- **No "must change password on next login" enforcement.** Staff-created
  client accounts could be flagged to force a change, but that needs a DB
  column, a migration, and a redirect-on-login flow — its own spec.

## Interface / contract

### Route

```
/settings  (any authenticated user — staff or client)
```

`ProtectedRoute` with no `requiredRole` (defaults to `"staff"`) would block
clients. This route needs to be reachable by both roles, so it is **not**
wrapped in `ProtectedRoute` — it uses a lighter guard that only checks
authentication (token present + user loaded), not role. Alternatively, if
adding a third `ProtectedRoute` mode is cleaner than a new component, the
prop can be `requiredRole={null}` meaning "any role." The implementer picks
the cleaner of the two; the contract is "any authenticated user."

### Page: `SettingsPage.tsx`

A form with three fields, no layout chrome beyond `AppShell`:

```
Mevcut şifre      [type=password, autoComplete=current-password]
Yeni şifre        [type=password, autoComplete=new-password]
Yeni şifre (tekrar) [type=password, autoComplete=new-password]
                                  [Şifreyi değiştir]
```

### `apiClient` change — the 401 problem

The existing `apiClient.request` intercepts **every** 401, clears the token,
and redirects to `/login` (spec 006). Spec 011's backend returns 401 for a
wrong `current_password` — deliberately, to match `/auth/login` and avoid
becoming a password oracle. Without a change, a user who mistypes their
current password gets **logged out** instead of seeing a form error.

Fix: `apiClient` gains a `postNoRedirect` method (or an options flag on
`request` — implementer's choice) that **does not** redirect on 401. Instead,
for any non-OK response (401 or 400), it parses the JSON `{"detail": "..."}`
body and throws an `ApiError` carrying `status` and `detail`. The
change-password form catches this and displays `detail`.

The existing `get`/`post`/`patch` methods are unchanged — every other
endpoint keeps the 401-redirect behaviour. Only `postNoRedirect` (used
solely by this screen) skips it.

### Behaviour

| Case | HTTP | UI |
|---|---|---|
| Happy path | 204 | Clear form, show "Şifreniz değiştirildi." success message. Stay on the page. |
| Wrong current password | 401 | Show the backend's `detail` ("E-posta veya şifre hatalı."). Do NOT redirect to /login. |
| Same as current | 400 | Show the backend's `detail` ("Yeni şifre mevcut şifreyle aynı olamaz."). |
| New ≠ confirm (client-side) | — | Show "Yeni şifreler eşleşmiyor." before submitting. |
| Network error | — | Show "Şifre değiştirilemedi." |

### Navigation

A link to `/settings` is added to `AppShell`'s user block (the bottom of the
sidebar, next to "Çıkış yap"), visible to both roles. Not in the main nav —
password change is an account action, not a destination. On mobile (top
bar), the link goes next to the "Çıkış" button.

## Acceptance criteria

- [x] Visiting `/settings` without a token redirects to `/login`
- [x] Both a staff and a client user can reach `/settings` (neither is
      bounced by role routing)
- [x] Correct current + different new password → success message, form
      cleared, and the old password no longer works for login (verifiable
      by attempting `/auth/login` with the old password)
- [x] Wrong current password → the form shows "E-posta veya şifre hatalı."
      and the user is **not** redirected to `/login`; the token is not
      cleared
- [x] New password === confirm but !== current → submits; backend returns
      400, form shows "Yeni şifre mevcut şifreyle aynı olamaz."
- [x] New password !== confirm → client-side error "Yeni şifreler
      eşleşmiyor.", no request sent
- [x] The "Şifre değiştir" link is visible in the AppShell for both staff
      and client users
- [x] `pnpm build`, `tsc --noEmit`, `biome check` all pass

## Test plan

No component-test framework in the project (spec 006 explicitly deferred
it). Verification is:

- `tsc --noEmit` + `pnpm build` + `biome check` pass (type safety, no lint
  errors).
- Manual: against the running dev server, exercise each row of the
  behaviour table above with both a staff and a client session.
- The 401-no-redirect assertion is the one that matters most: with the
  existing `apiClient`, wrong current password would log the user out.
  Verify the token is still in `localStorage` after a wrong-password
  attempt and the page has not navigated to `/login`.

## New dependencies / infra

None. Uses existing React, react-router, Tailwind, `apiClient`. The
`apiClient` change is internal to the existing file, not a new dependency.

## Open questions

1. Should the success message auto-dismiss after a few seconds, or stay
   until the user navigates away? Implemented as stay — a flash that
   vanishes before the user notices reads as "did anything happen?".
2. Should `/settings` be the route, or `/account`? `/settings` chosen —
   "account" implies profile editing (a non-goal here), "settings" is
   broader and leaves room for future account preferences without
   renaming.
