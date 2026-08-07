# 016 — Draft review workflow

Status: Done

## Problem

AI drafts go `pending → ready` with no human approval gate. A draft can be
copied and sent to a client the moment the LLM finishes, with no record of
who reviewed it. The Phase 2 exit criterion is explicit: *"AI output cannot
be exported as final without human approval."* There is also no way to edit
the AI output before approving it — the user must copy-paste into another
tool, which defeats the point of having the draft in the app.

## Non-goals

- **No multi-step approval chain** (paralegal → attorney → client). The
  TODO.md item "Confirm approval process" is still open; building a chain
  before the client decides the process is speculative. This spec adds a
  single approver: any staff member.
- **No version history of edits.** The edited text replaces `output_text`
  in place. A full diff/version graph is a Phase 3+ concern; the MVP need is
  "edit, then approve", not "track every keystroke".
- **No client-side approval.** Clients are read-only (spec 010); the
  approval is an internal staff action.
- **No export to PDF/DOCX.** "Export" here means marking the draft as
  approved and copyable. File-format export is a separate feature.

## Interface / contract

### Status model

The `ai_drafts.status` column gains two values on top of the existing
`pending`/`ready`/`failed`:

| Status   | Meaning                                              |
|----------|------------------------------------------------------|
| pending  | LLM generation in progress (existing)                |
| ready    | LLM finished, awaiting human review (existing)       |
| failed   | LLM call failed (existing)                           |
| approved | Staff reviewed and approved the (possibly edited) text |
| rejected | Staff reviewed and rejected the draft                |

No DB migration needed — `status` is a `VARCHAR(50)` with no CHECK
constraint. The new values are app-level.

### `PATCH /drafts/{draft_id}` (staff only) → 200 `DraftOut`

```python
class DraftUpdate(BaseModel):
    output_text: str | None = None       # edit the AI output before approving
    status: Literal["approved", "rejected"] | None = None
```

- `output_text` alone (no `status`): saves an in-progress edit, status stays
  `ready`. Lets the user iterate on the text without committing to approve.
- `status="approved"`: marks the draft approved. If `output_text` is also
  sent, it replaces the stored text atomically — the approved text is the
  edited text, not the pre-edit AI output. Requires `status == "ready"` (or
  already `approved` for re-approval after a further edit); a `pending` or
  `failed` draft cannot be approved (409 `"Taslak henüz hazır değil."`).
- `status="rejected"`: marks the draft rejected. Same `ready`/`approved`
  precondition — you can't reject a draft that hasn't been generated yet.
- Emits a `draft.approve` / `draft.reject` audit event (spec 014) with
  `target_type="ai_draft"`, `target_id=draft.id`, and
  `metadata={"template_name": ..., "edited": bool}` where `edited` is true
  if `output_text` was changed from the AI's original.
- No `draft.edit` audit event for save-without-status-change: the edits are
  intermediate state, not a committed action. Only approve/reject are
  auditable actions.

### `GET /drafts/{draft_id}` (staff only) → 200 `DraftOut`

Single-draft fetch. The existing `GET /files/{file_id}/drafts` lists all
drafts for a file; this endpoint fetches one by id, so the frontend can
poll a single draft's status after WebSocket reconnect without reloading
the whole list.

### Frontend

On the file detail page's drafts section, each `ready` draft gains:
- An editable `<textarea>` pre-filled with `output_text`, replacing the
  read-only `<pre>`. The user can edit before approving.
- "Kaydet" (save edit, stays ready), "Onayla" (approve), "Reddet" (reject)
  buttons.
- Approved drafts show a green "Onaylandı" tag and the (possibly edited)
  text, read-only. Rejected drafts show a red "Reddedildi" tag and the
  text, read-only, with a "Tekrar dene" button (re-generates from scratch,
  same as the existing failed-draft retry).

`draftTagFor` in `lib/status.ts` gains `approved` and `rejected` mappings.

### RLS

No new table — `ai_drafts` already has the staff-only RLS policy
(ADR-0007). The new statuses are app-level; no policy change needed.

## Acceptance criteria

- [ ] A `ready` draft can be approved via `PATCH /drafts/{id}` with
      `status="approved"`; the status becomes `approved`.
- [ ] A `ready` draft can be rejected via `PATCH /drafts/{id}` with
      `status="rejected"`; the status becomes `rejected`.
- [ ] Editing `output_text` without `status` saves the edit and leaves
      status `ready`.
- [ ] Approving with an edited `output_text` stores the edited text
      atomically — the approved text is the edited version.
- [ ] Approving a `pending` or `failed` draft returns 409.
- [ ] Each approve/reject emits a `draft.approve`/`draft.reject` audit
      event with `edited=true` if the text was changed.
- [ ] The frontend shows an editable textarea for `ready` drafts, and
      read-only text with an "Onaylandı"/"Reddedildi" tag for
      approved/rejected drafts.
- [ ] A client token cannot call `PATCH /drafts/{id}` (403, require_staff).

## Test plan

`tests/integration/test_draft_review.py`:
- Approve a ready draft → status `approved`, audit row exists.
- Reject a ready draft → status `rejected`, audit row exists.
- Edit text without status → text saved, status stays `ready`.
- Approve with edited text → stored text is the edited version.
- Approve a pending draft → 409.
- Approve a failed draft → 409.
- Client token → 403.
- Cross-firm: firm B cannot approve firm A's draft (404, RLS hides it).

`tests/unit/test_audit.py` already covers `record_audit` shape; no new
unit test needed for the helper.

## New dependencies / infra

None — no new table, no new library. The `Literal` import for
`DraftUpdate.status` is already in `pydantic`.

## Open questions

- Should "rejected" drafts be deletable, or kept for the audit trail?
  Current spec: kept. The audit event is the record; the draft row is the
  artifact. Deleting would lose the text that was rejected and why.
- Should there be a "request changes" status between ready and
  approved/rejected? Deferred — the single approver model doesn't need it;
  "save edit without status change" covers the "I'm iterating" case.
