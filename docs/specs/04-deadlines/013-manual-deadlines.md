# 013 — Manual deadline entry and editing

Status: Done

## Problem

Today every `deadlines` row is created by the OCR extraction pipeline
(spec 004). A firm has deadlines that never appear in an official letter —
a renewal date computed from the filing date, a reminder set by hand after a
phone call with the examiner, a court hearing date. With no route to create
or edit one, the only way to track these is outside the system (a sticky
note, a separate calendar), which is exactly the missed-deadline failure the
product exists to prevent. Spec 009's non-goals explicitly deferred this:
"Deadlines remain extraction-created only... Marking a deadline done is a
separate spec." This is that spec.

## Non-goals

- **No deadline rule engine.** Computing a deadline from a rule (e.g.
  "renewal = filing_date + 4 years") is Phase 3 (ROADMAP). Here the user types
  the date themselves; the system stores it verbatim.
- **No reminders / notification scheduling.** `deadlines.reminder_sent` exists
  but nothing reads it. A reminder engine is its own spec. This feature only
  sets the `due_date` and `status`; it does not wire any cron or email.
- **No soft-delete / delete.** A deadline created in error is cancelled
  (`status = "cancelled"`), not removed. Deletion would break the audit trail
  a future audit spec relies on, and a cancelled row already sorts out of the
  live groups (see `RESOLVED_DEADLINE_STATUSES` in `src/lib/status.ts`).
- **No bulk create.** One at a time. A CSV deadline import would be its own
  spec and is not asked for here.
- **No new tables or columns.** `deadlines` already carries `firm_id`,
  `file_id`, `deadline_type`, `due_date`, `description`, `status` and is
  covered by the ADR-0004 + ADR-0007 RLS policies. No migration, no ADR.
- **No client write access.** Clients read their own files' deadlines through
  the portal (spec 010); they never create or edit. Every route below is
  `require_staff`.
- **No distinction between manual and extraction-created rows at read time.**
  Both render identically in the Süreler view and the file detail page. A
  future audit spec records *how* a row was created; the `deadlines` table
  itself does not gain an `origin` column here.

## Interface / contract

### `POST /files/{file_id}/deadlines`  (staff only) -> 201 `DeadlineOut`

```python
class DeadlineCreate(BaseModel):
    deadline_type: str          # e.g. "Yenileme", "İtiraz süresi"
    due_date: date
    description: str | None = None
    status: str = "pending"     # "pending" | "completed" | "cancelled"
```

- 404 `"Dosya bulunamadı."` when `file_id` is not visible to the caller's firm
  (RLS hides a foreign firm's file; `db.get` returns `None`).
- 422 when `status` is not one of the three allowed values (Pydantic
  `Literal` validation, not a hand-rolled check).
- `firm_id` is stamped from `current_user.firm_id`, never from the body — the
  row belongs to the caller's firm, and the file's `firm_id` must match (RLS
  already guarantees the file is the caller's, so no extra assertion needed).
- `reminder_sent` defaults to `False` (the column's `server_default`).

### `PATCH /deadlines/{deadline_id}`  (staff only) -> 200 `DeadlineOut`

```python
class DeadlineUpdate(BaseModel):
    deadline_type: str | None = None
    due_date: date | None = None
    description: str | None = None
    status: str | None = None
```

- 404 `"Süre bulunamadı."` when the deadline is not visible to the caller
  (RLS-scoped `db.get`).
- Only the supplied fields are written (`model_dump(exclude_unset=True)`), the
  same pattern as `PATCH /files/{file_id}`. An empty body is a no-op that
  returns the unchanged row.
- `status`, when supplied, must be one of `"pending" | "completed" |
  "cancelled"` (422 otherwise).
- `file_id` and `firm_id` are **not** editable — a deadline cannot be moved to
  another file. There is no body field for either, by design.

### RLS

No policy change. `deadlines` is already tenant-scoped (ADR-0004) and
client-narrowed to owned files (ADR-0007). A staff session sees the firm's
deadlines; a client session sees only their own files' — and clients cannot
reach either route (`require_staff` returns 403 before any query).

### Frontend

- **File detail page** (`FileDetailPage.tsx`), deadlines section: a
  "Süre ekle" button reveals an inline form (`deadline_type` text input,
  `due_date` date input, `description` text input, "Ekle" / "İptal"). On
  success the new row is prepended to the in-memory list (most-urgent-first
  sort already exists via `compareDeadlines`).
- Each `DeadlineRow` gains two small actions: "Düzenle" (toggles an inline
  edit form bound to `PATCH /deadlines/{id}`) and a status toggle
  ("Tamamla" / "İptal et") that `PATCH`es `status` to `completed` /
  `cancelled`. Editing and status changes optimistically update the local
  list and roll back on error (same error pattern as the client-assign
  `select`).
- **Süreler page** (`DeadlinesPage.tsx`): unchanged. It already reads
  `GET /deadlines`, so a manually created deadline appears there with no
  extra work — this is the point of not adding an `origin` column.
- **Portal** (`PortalPage.tsx`): unchanged. Clients see manually created
  deadlines on their own files through the existing `GET /portal/files`; they
  have no create/edit controls (the routes are staff-gated, and the portal UI
  renders no action buttons).

## Acceptance criteria

- [ ] A staff user can `POST /files/{file_id}/deadlines` and the new row
      appears in `GET /files/{file_id}` (in `deadlines`) and in
      `GET /deadlines`
- [ ] A staff user can `PATCH /deadlines/{id}` to change `due_date`,
      `deadline_type`, `description`, and `status`; an unset field in the body
      leaves that column unchanged
- [ ] `POST` with an invalid `status` (e.g. `"foo"`) returns 422, and no row
      is created
- [ ] `PATCH /deadlines/{id}` with `file_id` or `firm_id` in the body has no
      effect — there is no such field on `DeadlineUpdate`
- [ ] A staff user from firm A cannot `POST` to firm B's `file_id` (404) nor
      `PATCH` firm B's `deadline_id` (404) — RLS, not an app-level filter
- [ ] A client calling `POST /files/{file_id}/deadlines` or
      `PATCH /deadlines/{id}` gets 403 (`require_staff`)
- [ ] A manually created deadline on a client's file is visible to that
      client via `GET /portal/files` (RLS already permits it; the route does
      not gate it)
- [ ] The file detail page can create, edit, and mark a deadline
      complete/cancelled; the Süreler page reflects the change without a
      reload of its own (it re-fetches on visit)
- [ ] All 004, 009, 010 acceptance criteria still hold

## Test plan

`tests/integration/test_manual_deadlines.py`, under the existing
`requires_disposable_db` guard, seeding one firm with a staff user, a client
user, and two files:

- happy path: staff `POST`s a deadline, then `GET /files/{id}` and
  `GET /deadlines` both contain it
- `PATCH` changes `due_date` and `status`; an omitted `description` is
  preserved (assert the column is unchanged)
- invalid `status` on `POST` → 422, assert no row was inserted (count via the
  admin engine)
- cross-firm: a second firm's staff `POST`ing to firm A's `file_id` → 404;
  `PATCH`ing firm A's `deadline_id` → 404
- client `POST` / `PATCH` → 403
- client `GET /portal/files` includes a manually created deadline on their
  own file (proves the manual row is not staff-gated at read time)
- `file_id`/`firm_id` in the `PATCH` body are ignored (send them, assert the
  row's `file_id`/`firm_id` are unchanged)

`tests/unit/test_deadlines.py` already covers extraction-created deadlines;
no new unit test is needed — the routes are thin and the integration test is
where the RLS and 403/404 behaviour lives.

## New dependencies / infra

None. No new tables, no migration, no ADR. Uses existing `Deadline` model,
`require_staff`, and the RLS policies already in place.

## Open questions

1. Should a cancelled deadline be re-openable (`cancelled` → `pending`)?
   Implemented as yes — `PATCH` accepts any of the three statuses in any
   direction. A deadline wrongly cancelled should not require a delete-and-
   recreate. If a state machine restriction is wanted later, it is a separate
   spec.
2. Should `deadline_type` be a free-text field or a controlled vocabulary?
   Free text for now — extraction (spec 004) already writes free-text
   `deadline_type` values, so constraining the manual path differently would
   make the two indistinguishable-at-read-time rows (a non-goal above) actually
   distinguishable. A vocabulary is a Phase 3 rule-engine concern.
