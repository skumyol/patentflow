# 014 — Audit log

Status: Done

## Problem

There is no record of who did what to which row. A deadline's `due_date`
changes and nobody can tell who changed it or when; a file is created,
assigned to a client, or closed and the action leaves no trace. The ROADMAP
(Phase 1) lists "Audit log" as an MVP build item, and TODO.md flags "Define
audit event taxonomy — no audit table yet." For a legal practice where
"why was this deadline moved?" is a real question with real consequences, the
absence of an audit trail is a gap, not a nicety.

## Non-goals

- **No tamper-evidence / hash chaining.** The table is append-only at the
  application level (no `UPDATE`/`DELETE` route exists), but a DBA can still
  `UPDATE audit_events`. A cryptographically chained log (like a merkle tree
  or a write-once WORM store) is its own spec and its own infra. The threat
  model here is "who did this, and when," not "prove to a court the log was
  not altered."
- **No retroactive backfill.** Every action before this spec ships is
  unlogged. There is no way to reconstruct it, and faking historical entries
  would defeat the purpose of an audit log. The log starts empty and grows
  from deployment forward.
- **No export, no retention policy, no KVKK review.** Export and retention
  (TODO.md: "Define backup/retention policy — pending KVKK review") are
  separate concerns. The log is retained indefinitely until a retention spec
  says otherwise.
- **No client access.** Clients never read audit events. The portal is
  read-only status (spec 010); an audit log of internal actions is not client
  data.
- **No audit of reads.** Only mutations (and the password change, which is a
  self-mutation) are logged. Logging every `GET` would drown the signal.
- **No per-field diff storage beyond a small JSONB `metadata` blob.** The log
  records the action and the target; the *before/after* of every column is not
  captured. A full field-level diff is a larger spec; the target id + action
  is enough to answer "who touched this file and when."

## Interface / contract

### Schema (one migration, with RLS in the same migration)

```sql
CREATE TABLE audit_events (
  id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  firm_id       UUID NOT NULL REFERENCES firms(id),
  actor_user_id UUID REFERENCES users(id),        -- NULL = system (e.g. a task)
  action        VARCHAR(50) NOT NULL,             -- see taxonomy below
  target_type   VARCHAR(50) NOT NULL,             -- 'patent_file' | 'deadline' | ...
  target_id     UUID,                             -- NULL = action has no single target
  metadata      JSONB NOT NULL DEFAULT '{}',      -- free-form, action-specific
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
```

`audit_events` is tenant-scoped → it carries `firm_id` and **must** get an RLS
policy in this same migration (ADR-0004: no new tenant-scoped table without
the policy). It is also client-invisible (ADR-0007): a client session must
see zero rows, so the policy is the `firm_id AND staff-only` shape used for
`documents`/`ai_drafts`/`user_feedback`.

```sql
ALTER TABLE audit_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_events FORCE ROW LEVEL SECURITY;
-- Two separate policies, not one cmd=* policy. A single policy with USING
-- (staff-only) + WITH CHECK (firm only) would deny a client's
-- INSERT ... RETURNING: PostgreSQL checks the RETURNING rows against the
-- SELECT policy's USING too, so a client changing their own password
-- (spec 011) and writing a password.change audit row would be denied by
-- the staff-only USING on the RETURNING read. Splitting into FOR SELECT
-- (staff-only) and FOR INSERT (firm only, WITH CHECK) means INSERT ...
-- RETURNING checks only the INSERT policy's WITH CHECK.
--
-- Additionally, AuditEvent.created_at uses a Python-side default (not
-- just server_default) so the ORM sets it before INSERT and doesn't use
-- INSERT ... RETURNING to fetch the server-generated value. This is a
-- belt-and-suspenders fix: even with split policies, avoiding RETURNING
-- entirely on an RLS table is safer and clearer.
CREATE POLICY tenant_isolation_select ON audit_events FOR SELECT
  USING (firm_id = current_setting('app.firm_id', true)::uuid
         AND NULLIF(current_setting('app.client_user_id', true), '') IS NULL);
CREATE POLICY tenant_isolation_insert ON audit_events FOR INSERT
  WITH CHECK (firm_id = current_setting('app.firm_id', true)::uuid);
```

Add `"audit_events"` to `TENANT_SCOPED_TABLES` in `app/models.py` and to
`TABLES_IN_DELETE_ORDER` in `tests/conftest.py` (first — it references
everything else, so it deletes before its parents).

### Event taxonomy

A closed string set, not free text. Each row below is one `action` value.

| `action` | `target_type` | `target_id` | `metadata` |
|---|---|---|---|
| `file.create` | `patent_file` | file id | `{"application_no": ...}` |
| `file.update` | `patent_file` | file id | `{"fields": ["status","title",...]}` |
| `file.assign_client` | `patent_file` | file id | `{"client_user_id": ...}` |
| `document.upload` | `document` | doc id | `{"file_id": ..., "filename": ...}` |
| `deadline.create` | `deadline` | deadline id | `{"file_id": ..., "deadline_type": ...}` |
| `deadline.update` | `deadline` | deadline id | `{"fields": [...]}` |
| `deadline.create` (extraction) | `deadline` | deadline id | `{"source": "extraction", "document_id": ...}` |
| `draft.create` | `ai_draft` | draft id | `{"file_id": ..., "template_name": ...}` |
| `client.create` | `user` | client user id | `{"email": ...}` |
| `password.change` | `user` | user id | `{}` (no values — never log passwords) |

`metadata` never carries secrets or PII beyond what the target row already
stores. `password.change` deliberately records nothing but the action and
target — the whole point is that the new/old password is not logged.

### Write helper

```python
def record_audit(
    db: Session,
    *,
    actor: CurrentUser | None,   # None = a background task / system action
    action: str,
    target_type: str,
    target_id: uuid.UUID | None,
    metadata: dict | None = None,
) -> None:
    """Append one audit_events row in the caller's firm context.

    Uses the same RLS-scoped `db` session the route already holds, so
    `app.firm_id` is set and the INSERT goes through the same policy every
    other write does. `actor` is None for system actions (extraction task);
    the row's `actor_user_id` is then NULL. Does not flush on its own — the
    caller's `db.flush()`/commit boundary covers it, so a rollback from a
    later error drops the audit row too (an event that did not happen is not
    logged).
    """
```

Called from each route listed in the taxonomy. The extraction task
(`app/tasks.py`'s `create_deadline_from_extraction` path) calls it with
`actor=None` and `metadata={"source": "extraction", ...}`.

### `GET /audit`  (staff only) -> `list[AuditEventOut]`

```python
class AuditEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    actor_user_id: uuid.UUID | None
    actor_email: str | None     # joined from users; NULL for system actions
    action: str
    target_type: str
    target_id: uuid.UUID | None
    metadata: dict
    created_at: datetime
```

| Param | Type | Default | Meaning |
|---|---|---|---|
| `target_type` | `str \| None` | `None` | Exact match on `audit_events.target_type`. |
| `action` | `str \| None` | `None` | Exact match on `audit_events.action`. |
| `target_id` | `uuid \| None` | `None` | Exact match on `audit_events.target_id` — "show me everything that touched this file." |

Ordered by `created_at` descending (newest first). No `firm_id` filter in the
query — RLS supplies it (ADR-0004). No pagination yet (same reasoning as spec
009: MVP scale). The `users` join for `actor_email` is RLS-covered on both
sides; a system action's `actor_user_id IS NULL` row drops out of an inner
join, so the join is a LEFT JOIN and `actor_email` is `None` for those rows.

### Frontend

- New route **`/audit`** (`AuditPage`), staff-only via `ProtectedRoute`
  (`requiredRole="staff"`). New sidebar nav item "Denetim" after "Süreler".
- A filter row: `target_type` `<select>` (Tümü / Dosya / Süre / Belge /
  Taslak / Müvekkil), and an optional `target_id` carried via query string when
  the user drills in from a file/deadline (see below).
- A table: time (`formatDateTime` — new helper, same `tr-TR` shape as
  `formatDate` but with HH:MM), actor email (or "Sistem"), action label
  (Turkish map in `status.ts`), target (a link to the file/deadline's page
  when `target_type` is `patent_file`).
- The file detail page gains a small "Denetim" link next to its title that
  opens `/audit?target_id={file.id}&target_type=patent_file`.

## Acceptance criteria

- [ ] Applying the migration creates `audit_events` with the RLS policy; a
      client session querying `audit_events` directly through the
      RLS-restricted engine returns zero rows (asserted at the DB level, like
      spec 010's documents/drafts assertion)
- [ ] Each action in the taxonomy produces exactly one `audit_events` row
      when the corresponding route succeeds, with the right `action`,
      `target_type`, and `target_id`
- [ ] A route that fails (4xx/5xx) produces **no** audit row — the event is
      logged only on success, because `record_audit` shares the caller's
      transaction and a rollback drops it
- [ ] `GET /audit` returns only the caller's firm's events, newest first;
      `?target_type=patent_file` and `?target_id=...` filter correctly
- [ ] A client calling `GET /audit` gets 403 (`require_staff`)
- [ ] A staff user from firm A sees zero of firm B's audit events (RLS, not
      an app-level filter)
- [ ] `password.change` rows carry no password material in `metadata`
- [ ] The `/audit` page renders the table with filters; drilling from a file
      opens it pre-filtered to that file
- [ ] All 001–013 acceptance criteria still hold

## Test plan

`tests/integration/test_audit_log.py`, under the existing `requires_disposable_db`
guard, seeding one firm with staff + client + files:

- after each logged action (file create/update, document upload, deadline
  create/update, draft create, client create, password change), assert
  exactly one `audit_events` row exists with the expected `action`/`target`
- a failed `POST /files` (e.g. duplicate-driven 4xx, or a 422) leaves no
  audit row (count via the admin engine before and after)
- `GET /audit?target_type=patent_file&target_id={id}` returns only that
  file's events
- client session: `GET /audit` → 403; and a direct RLS-restricted query on
  `audit_events` returns zero rows even though the firm has events (the
  ADR-0007 assertion)
- cross-firm: firm B's staff sees none of firm A's events
- `password.change` metadata is `{}` (assert no key contains "password")

`tests/unit/test_audit.py` — the `record_audit` helper directly: with a
mocked session, assert it builds a row with the right columns and does not
flush. (Pure unit, no DB.)

## New dependencies / infra

None — no new library. One migration adding `audit_events` + its RLS policy.
The RLS policy reuses the existing `app.firm_id` / `app.client_user_id`
session settings (ADR-0004, ADR-0007); no new ADR is needed because the
access model is the same one ADR-0007 already defined for staff-only tables.

## Open questions

1. **Retention.** TODO.md flags KVKK review pending. Until that lands, the
   log grows unbounded. At MVP scale (one firm, hundreds of actions/month)
   this is fine; a retention/cleanup job is a separate spec after the KVKK
   review.
2. **Should extraction-created deadlines be logged as `deadline.create`?**
   Yes — implemented with `actor=None` and `metadata.source="extraction"`.
   The action is the same; the actor distinguishes a human from the pipeline.
3. **Pagination.** Same trigger as spec 009: revisit when a firm exceeds
   ~500 events. `LIMIT`/cursor then.
