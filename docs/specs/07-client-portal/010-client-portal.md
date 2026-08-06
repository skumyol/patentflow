# 010 — Müvekkil Portalı (client portal)

Status: Approved

## Problem

A patent applicant currently has no way to see the status of their own
applications. Every status question arrives as a phone call or email to the
firm, and the answer is re-typed by hand from the file screen. Screen spec
`09_client_portal_status.md` calls for "the client seeing their own portfolio
and pending actions, simply"; the reference design's sidebar lists a
**Müvekkil Portalı** section with nothing behind it.

There is no notion of a client user in the system at all: `users` has no
role, and `patent_files` has no link to whoever the application belongs to.

## Non-goals

- **No client self-registration.** `POST /auth/register` stays staff-only in
  effect: it creates a firm, which a client must never do. Client accounts
  are created by staff (see interface below). A public client signup flow
  needs its own spec and an email-verification story.
- **No document access for clients.** Not the official letters, not the OCR
  text, not the extracted fields. Blanket denial at the policy level per
  ADR-0007.
- **No AI draft access for clients.** ADR-002 requires human review before a
  draft is shown to anyone; a client reading an unreviewed objection draft
  is the failure that rule exists to prevent.
- **No client-initiated actions.** No approving, commenting, uploading, or
  requesting. The portal is strictly read-only in v1. "Awaiting client
  approval" as a workflow is a separate spec.
- **No narrowing of the `users` policy.** A client session can still, in
  principle, read the firm's user rows at the database level. No route
  exposes this, and the register/login path is too subtle to disturb here —
  see ADR-0007's Consequences. Known gap, deliberately left.
- **No email notification to clients.** No mail infrastructure exists yet.
- **No separate client subdomain or branding.**

## Interface / contract

### Schema (one migration, with RLS in the same migration)

```sql
ALTER TABLE users ADD COLUMN role VARCHAR(20)
  NOT NULL DEFAULT 'staff';                    -- 'staff' | 'client'
ALTER TABLE patent_files ADD COLUMN client_user_id UUID
  REFERENCES users(id);                        -- nullable; NULL = no client
CREATE INDEX ix_patent_files_client_user_id
  ON patent_files (client_user_id);
```

Existing rows default to `role = 'staff'` and `client_user_id = NULL`, so
every current user keeps exactly today's access and no existing file is
visible to any client.

### RLS policy changes (ADR-0007)

`app.client_user_id` is read via
`NULLIF(current_setting('app.client_user_id', true), '')` everywhere — an
empty string would otherwise reach `::uuid` and raise, turning a
mis-set session into a 500 instead of a denial.

| Table | Client session sees |
|---|---|
| `patent_files` | rows where `client_user_id` = the session's client |
| `deadlines` | deadlines whose `file_id` is one of the above |
| `documents` | nothing |
| `ai_drafts` | nothing |
| `user_feedback` | nothing |
| `users` | unchanged (see non-goals) |

Staff sessions (no `app.client_user_id`) are unaffected in every case.

### Session context — `app/security.py`

`get_current_user` gains a second `set_config`, and `CurrentUser` gains
`role`:

1. set `app.firm_id` (unchanged),
2. `SELECT email, role FROM users WHERE id = :uid` — role comes from the
   database, never from the JWT (ADR-0007),
3. if `role == 'client'`, set `app.client_user_id` to the user's id.

Step 2 runs before step 3 on purpose: the lookup must not be scoped by a
variable derived from its own result.

### Route guards

```python
def require_staff(current_user: CurrentUser = Depends(get_current_user)) -> CurrentUser
```

403 `"Bu işlem için yetkiniz yok."` when `role != "staff"`. Applied to every
mutating route: `POST /files`, `PATCH /files/{id}`,
`POST /files/{id}/documents`, `POST /files/{id}/drafts`, and
`GET /files/{id}/drafts` (a read, but of draft content clients must not
see).

### New endpoints

```
POST /clients            (staff only)  -> ClientOut
  body: { email, password, full_name? }
  Creates a role='client' user in the caller's firm.

GET  /clients            (staff only)  -> list[ClientOut]

PATCH /files/{file_id}/client   (staff only) -> PatentFileOut
  body: { client_user_id: UUID | null }
  Assigns or clears the file's client. 422 if that user is not a
  role='client' user in the same firm.

GET  /portal/files       (client only) -> list[PortalFileOut]
```

```python
class PortalFileOut(BaseModel):
    id: uuid.UUID
    application_no: str
    title: str | None
    status: str
    filing_date: date | None
    deadlines: list[DeadlineOut]      # own files' deadlines only
```

`PortalFileOut` deliberately omits `applicant`, `inventor`, `documents` and
`drafts` — the schema is the second line of defence behind RLS, so a policy
mistake still cannot serialise a document into a client response.

### Frontend

- Route **`/portal`**, rendered for `role === "client"`.
- `ProtectedRoute` redirects by role: a client landing on `/dashboard`,
  `/deadlines` or `/files/:id` goes to `/portal`; staff hitting `/portal`
  goes to `/dashboard`. Without this a client sees a broken staff screen
  rather than a denial.
- `AppShell` renders the client nav (a single "Dosyalarım") when the user is
  a client — no Dosyalar/Süreler links they cannot use.
- Portal screen: the client's files as cards, each with status and its
  deadlines inline using the existing `deadlineTagFor` urgency treatment.
- Staff-side: a client `<select>` on the file detail page to assign the
  file's client, populated from `GET /clients`.
- `CurrentUser` in `types.ts` gains `role`.

## Acceptance criteria

- [x] Applying the migration leaves every existing user `role='staff'` and
      every existing file `client_user_id=NULL`; staff access is unchanged
- [x] A client session's `GET /portal/files` returns only files assigned to
      that client — a second client in the same firm sees none of them
- [x] A client session reading `documents`, `ai_drafts` or `user_feedback`
      through **any** query returns zero rows (asserted at the DB level, not
      just through routes)
- [x] A client calling `POST /files`, `POST /files/{id}/documents`,
      `POST /files/{id}/drafts` or `GET /files/{id}/drafts` gets 403
- [x] A client calling `GET /files` or `GET /deadlines` sees only their own
      files' data (RLS, not route logic)
- [x] `PATCH /files/{id}/client` rejects a user id that is staff, or that
      belongs to another firm
- [x] Staff and client are routed to their own screens; neither can reach
      the other's by typing the URL
- [x] All 001–009 acceptance criteria still hold

## Test plan

`tests/integration/test_client_portal.py`, under the existing
`requires_disposable_db` guard, seeding one firm with staff + two clients +
their files:

- client A's `GET /portal/files` contains A's file and not B's
- client A querying `documents`/`ai_drafts` **directly through the
  RLS-restricted engine** returns zero rows even though the firm has both —
  this is the assertion that proves ADR-0007 rather than the route
- each mutating route returns 403 for a client token
- a staff session's results are identical before and after the migration
  (no regression to dimension one)
- `PATCH /files/{id}/client` with a staff user id → 422

The cross-client case matters more than the cross-firm one here: two clients
of the *same* firm share a `firm_id`, so the ADR-0004 policy alone does
nothing to separate them. A test seeding only one client would pass whether
or not the new clause worked.

## New dependencies / infra

None. One migration, no new services.
[ADR-0007](../../adr/0007-client-portal-access-second-rls-dimension.md)
covers the access-model decision.

## Open questions

1. Should a client see deadlines that are already `completed`? Implemented
   as yes — "we filed your response on 12.03" is reassurance, not noise.
2. Password delivery for staff-created client accounts is out of scope; for
   now staff set an initial password and communicate it out of band. Needs
   resolving before this is customer-facing.
