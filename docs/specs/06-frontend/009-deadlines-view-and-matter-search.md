# 009 — Süreler view, matter search/filter, and a compact layout

Status: Approved

## Problem

Three gaps between what shipped (006–008) and the reference design in
`docs/design/patentflow_tr_reference_website.html`:

1. **Deadlines are only visible one file at a time.** `GET /files/{id}`
   returns a file's deadlines, so the only way to answer "what is due this
   week across the firm?" is to open every file in turn. For a product whose
   core value is not missing a TÜRKPATENT deadline, that is the wrong shape.
   The reference sidebar has a dedicated **Süreler** section; there is no
   route and no endpoint behind it.
2. **The matter list is flat and unsearchable.** Spec 007 listed search as a
   non-goal ("no evidence yet that the file count justifies it"). Screen spec
   `02_matter_list.md` specifies "searchable and filterable list of patent
   matters", and a real firm's list is hundreds of files. This spec reverses
   that non-goal deliberately.
3. **The layout is much airier than the reference.** The app uses
   `max-w-4xl`, `rounded-[28px]` and `p-6` on every surface; the reference's
   in-app mockup uses `border-radius:18px`, `padding:15px`, `font-size:11–12px`
   labels and a two-column card grid. The result is that a screen shows a
   fraction of the information the design intended.

## Non-goals

- **No "Bugünkü İş Masası" dashboard rebuild.** The reference's 4-up stat
  grid + "Öncelikli İşler" work list is a separate screen
  (`01_dashboard_today_ip_desk.md`) and is not built here. The existing
  dashboard keeps its current structure, restyled.
- **No client portal.** Covered by spec 010 / ADR-0007.
- **No manual deadline creation or editing.** Deadlines remain
  extraction-created only (spec 004). This screen reads them; it does not
  write them. Marking a deadline done is a separate spec.
- **No new tables or columns.** `deadlines` already carries `firm_id` and is
  covered by the ADR-0004 RLS policy, so no migration and no ADR.
- **No pagination.** Firms at MVP scale have hundreds of files, not
  hundreds of thousands; `LIMIT` without offset UI would be a half-measure.
  Revisit at the trigger below.
- **No saved filters, sorting UI, or column config.**

## Interface / contract

### `GET /deadlines`

Every deadline in the caller's firm, with the file context needed to render
a row without a second request.

| Param | Type | Default | Meaning |
|---|---|---|---|
| `status` | `str \| None` | `None` | Exact match on `deadlines.status`. Omitted = all. |
| `due_before` | `date \| None` | `None` | Only deadlines with `due_date <= due_before`. |

Response `list[DeadlineWithFileOut]`, ordered by `due_date` ascending:

```python
class DeadlineWithFileOut(BaseModel):
    id: uuid.UUID
    file_id: uuid.UUID
    deadline_type: str
    due_date: date
    description: str | None
    status: str
    # File context, joined from patent_files:
    application_no: str
    file_title: str | None
```

Tenant scoping is the existing RLS policy on `deadlines` — the query adds no
`firm_id` filter of its own and must not need one (ADR-0004). The join to
`patent_files` is likewise RLS-covered on both sides.

### `GET /files` — new query params

| Param | Type | Default | Meaning |
|---|---|---|---|
| `q` | `str \| None` | `None` | Case-insensitive substring match against `application_no`, `title`, or `applicant`. |
| `status` | `str \| None` | `None` | Exact match on `patent_files.status`. |

Existing behaviour with no params is unchanged (all files, newest first).
`q` is matched with `ILIKE` on an escaped pattern — `%` and `_` in user
input must not act as wildcards.

### Frontend

- New route **`/deadlines`** (`SureLerPage` → `DeadlinesPage`), reachable
  from a new sidebar nav item "Süreler". `AppShell`'s nav grows from one
  item to two; the active-item logic is unchanged.
- The page groups rows into **Geciken** (overdue), **Bu hafta** (0–7 days),
  **Yaklaşan** (8+ days) and **Tamamlanan**, each a labelled section, reusing
  `deadlineTagFor` / `compareDeadlines` from `src/lib/status.ts`. Each row
  links to its file.
- A status filter (`Tümü` / `Bekleyen` / `Tamamlanan`) driven by the
  `status` param.
- Dashboard gains a search input (debounced, `q`) and a status `<select>`,
  both driving `GET /files`.

### Design tokens — compact pass

Applied across all screens; no new colour tokens.

| Surface | Before | After (reference) |
|---|---|---|
| Content container | `max-w-4xl` | `max-w-6xl` |
| Outer card radius | `rounded-[28px]` | `rounded-[22px]` |
| Inner row/card radius | `rounded-2xl` | `rounded-[14px]` |
| Card padding | `p-6` | `p-4` |
| Section vertical rhythm | `space-y-6` | `space-y-4` |
| Stat card number | `text-3xl` | `text-2xl` |
| List row padding | `px-6 py-4` | `px-4 py-2.5` |

The `.ui-label` treatment (11px, uppercase, `tracking-[0.08em]`, muted) is
unchanged — it already matches.

## Acceptance criteria

- [x] `GET /deadlines` returns only the caller's firm's deadlines, each
      carrying `application_no` and `file_title`, ordered by `due_date`
- [x] `GET /deadlines?status=pending` excludes completed deadlines;
      `?due_before=YYYY-MM-DD` excludes later ones
- [x] A user from firm A calling `GET /deadlines` sees zero of firm B's
      deadlines (RLS, not an app-level filter)
- [x] `GET /files?q=` matches on application_no, title and applicant,
      case-insensitively; a `q` containing `%` or `_` matches those
      characters literally rather than acting as a wildcard
- [x] `/deadlines` renders the four groups, empty groups omitted, each row
      linking to its file; overdue rows carry the red urgency tag
- [x] Dashboard search narrows the file list; clearing it restores the list
- [x] All 006–008 acceptance criteria still hold, including the live
      WebSocket status flips

## Test plan

- `tests/unit/test_files_search.py` — the `ILIKE` escaping specifically:
  a file titled `100%_rapor` must be found by `q=100%`, and `q=%` must not
  match every row. This is the branch most likely to be wrong and silently
  so.
- `tests/integration/test_deadlines_endpoint.py` — two firms with deadlines,
  assert firm A's token sees only its own; assert the `status` and
  `due_before` filters. Marked with the existing `requires_disposable_db`
  guard.
- Frontend grouping thresholds via `pnpm test` against `src/lib/status.ts`,
  same pattern as the existing deadline tests — no new runner.
- Manual: the 007 WebSocket checks still pass after the token changes.

## New dependencies / infra

None. No new tables, no migration, no ADR — `deadlines` and `patent_files`
are already tenant-scoped and RLS-covered.

## Open questions

1. Should "Bu hafta" be 7 calendar days or "until Sunday"? Implemented as
   7 calendar days — it does not shift meaning depending on which weekday
   the user opens the app.
2. Pagination revisit trigger: when any single firm exceeds ~500 files or
   ~500 open deadlines, `GET /files` / `GET /deadlines` need `LIMIT`/cursor.
