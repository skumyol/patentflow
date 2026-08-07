# 022 — In-app deadline urgency alerts

Status: Done

## Problem

Mert's core requirement: "hiçbir işlemi kaçırmamak" (never miss a
deadline). The current Süreler page shows deadlines grouped by section
(Geciken / Bu hafta / Yaklaşan / Tamamlanan) with color-coded tags, but
the user has to navigate there to see them. There is no nav badge, no
dashboard alert, no sound — nothing that grabs attention when a deadline
is overdue or due today.

## Non-goals

- **No email reminders.** No mail infrastructure exists (spec 010
  non-goal). Email reminders are a separate spec (021) blocked on email
  infra.
- **No push notifications.** Browser push requires a service worker,
  VAPID keys, and user permission — out of scope for MVP.
- **No SMS.** Out of scope.
- **No deadline rule engine.** This spec reads existing `deadlines.due_date`
  and computes urgency from the date. It does not create or modify
  deadlines. Phase 3 is separate.
- **No new tables or columns.** This is a read-only view over the
  existing `deadlines` table.

## Interface / contract

### `GET /deadlines/urgency` (staff only) -> `DeadlineUrgencyOut`

Returns counts of pending deadlines grouped by urgency level:

```json
{
  "overdue": 3,
  "due_today": 1,
  "due_within_7_days": 5,
  "due_within_30_days": 12
}
```

Counts are **independent** (not cumulative):
- `overdue`: `due_date < today`
- `due_today`: `due_date == today`
- `due_within_7_days`: `today < due_date <= today + 7`
- `due_within_30_days`: `today + 7 < due_date <= today + 30`

RLS-scoped (ADR-0004) — no `firm_id` filter in the query.

### Frontend changes

1. **Nav badge** (`AppShell.tsx`): a red badge on the "Süreler" nav link
   showing `overdue + due_today` count. Polls `/deadlines/urgency` every
   60 seconds while the app is open.

2. **Sound alert** (`AppShell.tsx`): on first load (and when the count
   increases), if `overdue + due_today > 0`, play a short notification
   sound. Respects browser autoplay policies (requires user interaction
   first — the sound plays after login, not on the login page).

3. **Dashboard alert banner** (`DashboardPage.tsx`): if `overdue > 0` or
   `due_today > 0`, show a prominent red banner at the top of the
   dashboard with the counts and a link to `/süreler`.

4. **Deadline page emphasis** (`DeadlinesPage.tsx`): the "Geciken"
   section already renders with red tags. Add a pulsing dot animation
   to the section heading when `overdue > 0`.

## Acceptance criteria

- [ ] `GET /deadlines/urgency` returns correct counts for each urgency
      level.
- [ ] A client user calling the endpoint gets 403.
- [ ] The nav badge shows `overdue + due_today` count, updates every 60s.
- [ ] The nav badge is hidden when the count is 0.
- [ ] A sound plays when `overdue + due_today > 0` on first load after
      login.
- [ ] The dashboard shows a red alert banner when `overdue > 0` or
      `due_today > 0`.
- [ ] The "Geciken" section heading has a pulsing dot when it contains
      overdue deadlines.

## Test plan

- `test_urgency_counts` — create deadlines in each urgency bucket
  (overdue, today, 3 days, 20 days, completed), verify counts.
- `test_urgency_denied_for_client` — client token gets 403.
- `test_urgency_excludes_completed` — completed/cancelled deadlines are
  not counted.

## New dependencies / infra

None. The sound is a short embedded base64 WAV — no external audio file
or CDN dependency.

## Open questions

- Should the sound repeat, or play only once per session? MVP: once per
  session (stored in sessionStorage to avoid replaying on every page
  navigation).
- Should the poll interval be configurable? MVP: fixed 60s.
