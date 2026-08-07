# 018 — Reports dashboard

Status: Done

## Problem

There is no single view that shows the firm's deadline risk, AI draft
throughput, and matter distribution. An attorney or ops specialist has to
open each matter individually to see where things stand. The system overview
(specs/system/system_overview.md) lists success metrics — deadline risk, AI
draft states, accepted-after-review share — and none of them are surfaced
anywhere today. `/reports` does not exist in the backend.

## Non-goals

- **No CSV/XLSX export of report data.** Export is a separate feature; the
  dashboard renders figures only.
- **No per-user or per-client productivity breakdowns.** That requires
  instrumentation (time-to-summarise, time-to-draft) that is not collected.
- **No AI cost / token-usage reporting.** `ai_drafts.token_usage` is
  captured but aggregation is out of scope here.
- **No materialised reporting table.** At MVP data volumes every figure is
  computable on the fly from the owning modules' tables; a snapshot table
  would add a staleness failure mode for no gain.
- **No client access.** Reports are internal. The client portal (spec 010)
  is read-only status for a single matter, not firm-wide metrics.
- **No time-to-summarise / time-to-draft metrics.** These need request
  timing that is not yet collected — listed as an open question, not built
  here.
- **No matters-by-stage or matters-by-risk-level.** `patent_files` has no
  `stage` or `risk_level` column. Adding them would require a migration +
  business logic to compute risk (a Phase 3 deadline-rule-engine concern).
  This spec reports on what the schema actually holds: `status`.

## Interface / contract

### `GET /reports`  (staff only) -> `ReportSummary`

Guarded by `require_staff` (same dependency as every other write route).
Clients get 403. No new permission token — the existing `staff` role is the
gate, since patentflow has no `firm_admin` / `attorney` / `ops_specialist`
distinction (roles are `staff` | `client`, per `app/security.py`).

```python
class ReportSummary(BaseModel):
    matters_by_status: dict[str, int]       # GROUP BY patent_files.status
    overdue_deadlines: int                  # due_date < today AND status = 'pending'
    deadlines_due_within_30_days: int       # due_date <= today+30 AND status = 'pending'
    ai_drafts_by_state: dict[str, int]      # GROUP BY ai_drafts.status (pending/ready/failed/approved/rejected)
    ai_drafts_accepted_share: float         # approved / total (0.0 if no drafts)
```

Every figure is computed from RLS-scoped queries — the route's `db` session
already has `app.firm_id` set by `get_current_user`, so a report can never
widen a user's visibility. No `firm_id` filter in the query; RLS supplies it
(ADR-0004). No new tables — reporting reads `patent_files`, `deadlines`, and
`ai_drafts` through the same session every other route uses.

### Metrics computed

| Metric | Source table |
|---|---|
| Matters by status | `patent_files` |
| Overdue deadline count | `deadlines` where `due_date < today` and `status = 'pending'` |
| Deadlines due within 30 days | `deadlines` where `due_date <= today + 30` and `status = 'pending'` |
| AI drafts by state | `ai_drafts.status` |
| Share of drafts accepted after human review | `ai_drafts` approved / total |

### Frontend

- New route **`/reports`** (`ReportsPage`), staff-only via `ProtectedRoute`.
  New sidebar nav item "Raporlar". (Frontend paths are English —
  `/dashboard`, `/deadlines`, `/audit` — with Turkish labels. Following that
  convention: path `/reports`, label "Raporlar".)
- A grid of summary cards: overdue deadlines (red if > 0), deadlines due in
  30 days, AI drafts awaiting review, accepted-after-review share.
- Two small CSS bar charts: matters by status, AI drafts by state. No chart
  library — bars are `div` widths, MVP scale.
- No filters beyond the firm scope (MVP scale — no date range, no
  per-attorney breakdown).

## Acceptance criteria

- [ ] A staff user can `GET /reports` and receives all five figure groups.
- [ ] A client user calling `GET /reports` gets 403.
- [ ] Every figure is scoped to the caller's firm — a matter in firm B is
      never counted in firm A's report (RLS guarantees this; a test confirms
      it).
- [ ] `ai_drafts_accepted_share` is `0.0` when there are no drafts, not a
      divide-by-zero.
- [ ] Overdue count uses `due_date < today` and `status = 'pending'` only —
      a cancelled/completed deadline is not counted as overdue.

## Test plan

- `test_reports_scoped_to_firm` — create matters in two firms, call
  `/reports` as firm A's staff user, assert firm B's matters are absent from
  every figure.
- `test_reports_denied_for_client` — a client token gets 403.
- `test_reports_accepted_share_no_divide_by_zero` — firm with zero drafts
  returns `0.0`.
- `test_reports_overdue_excludes_closed` — a deadline with a past
  `due_date` but cancelled status is not in `overdue_deadlines`.

## New dependencies / infra

None. No new tables, no new ADR. Uses the existing RLS-scoped session and
the `require_staff` dependency.

## Open questions

- Time-to-summarise and time-to-draft metrics need request timing that is
  not collected. Out of scope here; flagged for a future instrumentation
  spec.
- Matters-by-stage and matters-by-risk-level were dropped from this spec
  because `patent_files` has no `stage` or `risk_level` column. If these
  become needed, a separate spec should add the columns + the business logic
  to populate them (risk level is a Phase 3 deadline-rule-engine concern).
