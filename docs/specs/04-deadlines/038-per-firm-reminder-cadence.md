# 038 — Per-firm reminder cadence

Status: Done

> **Supersedes spec 021 non-goals:** spec 021 explicitly deferred
> per-firm reminder configuration to V2 ("No reminder UI settings
> page. The reminder days are env-var configured by the operator. A
> firm-admin settings page is V2."). This spec picks up that V2 item.
> It does **not** supersede the other spec 021 non-goal ("No
> configurable per-deadline reminder schedule") — this is per-firm,
> not per-deadline.

## Problem

`REMINDER_DAYS` (default `30,14,7,1`) and `SMS_REMINDER_LEVELS`
(default `7,1`) are global env vars in `settings.py`. Every firm gets
the same reminder cadence. A firm that wants reminders at 60/30/14/7/1
days, or a firm that wants SMS for 14-day reminders too, cannot do so
without changing the global env var — which affects every other firm
on the deployment. The reminder task (`send_deadline_reminders` in
`app/tasks.py`) calls `get_reminder_days()` and
`get_sms_reminder_levels()` once before the firm loop (lines 887-888)
and uses the same values for all firms.

## Non-goals

- **No per-deadline reminder overrides.** This spec adds per-firm
  defaults, not a "remind me N days before" field on each individual
  deadline. Per-deadline remains V2 (spec 021 non-goal, unchanged).
- **No reminder recipient UI.** `reminder_recipient` (who receives
  reminders) stays a global env var. Per-firm recipient configuration
  is a separate concern.
- **No overdue escalation cadence change.** The overdue cadence
  (day -1, then every 7 days) is a hardcoded product decision per
  spec 021 and stays global. Only the pre-due-date reminder days and
  SMS levels become per-firm.
- **No reminder preview / "send now" button.** The UI shows and edits
  the cadence; it does not trigger a test reminder. That's a separate
  feature.

## Interface / contract

### DB — `firms` table (extend)

Two new nullable columns on `firms` (same pattern as `etebs_token` —
single firm-scoped value, no new table):

```python
class Firm(Base):
    # ...existing...
    # Per-firm reminder cadence (spec 038). When NULL, falls back to
    # the global settings.reminder_days / settings.sms_reminder_levels
    # env vars. Comma-separated day values, same format as the env vars.
    reminder_days: Mapped[str | None] = mapped_column(Text, nullable=True)
    sms_reminder_levels: Mapped[str | None] = mapped_column(Text, nullable=True)
```

`firms` is the tenant root table, not tenant-scoped, so these columns
are not subject to RLS — they are readable/writable only by the firm's
own staff via the endpoints below.

Alembic migration: `ALTER TABLE firms ADD COLUMN reminder_days TEXT,
ADD COLUMN sms_reminder_levels TEXT` (both nullable, no default, no
backfill — NULL means "use global env var").

### `GET /settings/reminders` (staff only) → 200

Returns the firm's current reminder cadence, with the resolved values
(what's actually in effect after fallback) and whether they come from
per-firm config or the global default.

```python
class ReminderSettingsOut(BaseModel):
    reminder_days: list[int]           # resolved, e.g. [30, 14, 7, 1]
    sms_reminder_levels: list[int]     # resolved, e.g. [7, 1]
    source: str                        # "per_firm" | "global_default"
```

The endpoint reads `firm.reminder_days` / `firm.sms_reminder_levels`.
If the column is NULL, it parses the global `settings.reminder_days` /
`settings.sms_reminder_levels` and sets `source = "global_default"`.
If the column is set, it parses that and sets `source = "per_firm"`.

### `PUT /settings/reminders` (staff only) → 200

Sets the firm's per-firm reminder cadence.

```python
class ReminderSettingsIn(BaseModel):
    reminder_days: list[int]      # e.g. [30, 14, 7, 1]
    sms_reminder_levels: list[int] # e.g. [7, 1]
```

Validation:
- `reminder_days` must be a non-empty list of positive integers,
  sorted descending by the endpoint before storage (canonical form).
- `sms_reminder_levels` must be a list of positive integers, each of
  which appears in `reminder_days` (you can't SMS at a level that
  doesn't get an email reminder). 400 if any SMS level is not in
  `reminder_days`.
- Duplicates are rejected (400).
- The values are stored as comma-separated strings in the `firms`
  columns (e.g. `"30,14,7,1"`), matching the env-var format.

Returns `ReminderSettingsOut` with `source = "per_firm"`.

### `DELETE /settings/reminders` (staff only) → 200

Sets both columns to NULL, reverting to the global env-var defaults.
Returns `ReminderSettingsOut` with `source = "global_default"` and
the parsed global values.

### `app/reminders.py` — change `get_reminder_days` / `get_sms_reminder_levels`

Both functions gain an optional `firm` parameter. When a `Firm` object
is passed and its column is non-NULL, they parse the firm's column.
When the column is NULL or no firm is passed, they fall back to the
global `settings.*` env var (current behavior).

```python
def get_reminder_days(firm: Firm | None = None) -> list[int]:
    """Parse reminder days from the firm's column, falling back to
    settings.reminder_days when the column is NULL or firm is None."""

def get_sms_reminder_levels(firm: Firm | None = None) -> list[int]:
    """Parse SMS reminder levels from the firm's column, falling back
    to settings.sms_reminder_levels when NULL or firm is None."""
```

### `app/tasks.py` — move the calls inside the firm loop

In `send_deadline_reminders`, the two calls move from before the loop
to inside it, passing the firm object:

```python
# Before (global, once):
reminder_days = get_reminder_days()
sms_levels = get_sms_reminder_levels()
for fid in firm_ids:
    ...

# After (per-firm, inside loop):
for fid in firm_ids:
    db = _get_worker_session(fid)
    firm = db.get_one(Firm, fid)
    reminder_days = get_reminder_days(firm)
    sms_levels = get_sms_reminder_levels(firm)
    candidates = find_deadlines_for_reminder(db, today, reminder_days)
    ...
```

The `Firm` row is already loaded for the RLS context; reading two
extra columns from it is a single query that's already happening.

### Frontend — `SettingsPage.tsx` (extend, alongside spec 036)

A new `ReminderSettingsSection` (staff-only), placed after the
SMTP/SMS sections from spec 036:

- `GET /settings/reminders` on mount → show the current cadence.
  - Show `source`: "Firma özel ayarı" (per_firm) or "Genel varsayılan"
    (global_default) as a badge.
  - Display the current `reminder_days` as editable number inputs (or
    a comma-separated text field — simpler for MVP).
  - Display `sms_reminder_levels` as checkboxes: one per value in
    `reminder_days`, checked if that level is in
    `sms_reminder_levels`.
- `PUT /settings/reminders` on save → validate client-side that SMS
  levels are a subset of reminder days, then submit.
- `DELETE /settings/reminders` → "Genel varsayılana dön" button,
  reverts to global.

Labels (Turkish):
- Section title: "Hatırlatma takvimi"
- `reminder_days`: "Hatırlatma günleri (vade öncesi gün sayıları)"
- `sms_reminder_levels`: "SMS ile hatırlatılacak seviyeler"
- Helper: "Boş bırakılırsa genel sunucu ayarı kullanılır."

## Acceptance criteria

- [ ] `firms` table has `reminder_days` and `sms_reminder_levels`
      columns (nullable TEXT), added via Alembic migration.
- [ ] `GET /settings/reminders` returns the resolved cadence and
      `source` ("per_firm" or "global_default").
- [ ] `PUT /settings/reminders` with `[30,14,7,1]` and `[7,1]` stores
      `"30,14,7,1"` and `"7,1"` in the firm's columns; subsequent GET
      returns `source = "per_firm"`.
- [ ] `PUT /settings/reminders` with an SMS level not in
      `reminder_days` returns 400.
- [ ] `DELETE /settings/reminders` sets both columns to NULL;
      subsequent GET returns `source = "global_default"` with the
      env-var values.
- [ ] `send_deadline_reminders` with a firm that has
      `reminder_days = "60,30,14,7,1"` sends reminders at those days,
      not the global `30,14,7,1`.
- [ ] `send_deadline_reminders` with a firm that has `reminder_days =
      NULL` uses the global `settings.reminder_days` (backward
      compatible — existing deployments with no per-firm config behave
      identically).
- [ ] A firm with `sms_reminder_levels = "14,7,1"` sends SMS for
      14-day reminders; a firm with NULL uses the global `7,1`.
- [ ] All three endpoints return 403 for client-role users.
- [ ] The `SettingsPage.tsx` reminder section shows and edits the
      cadence, with the source badge and the revert button.

## Test plan

`tests/integration/test_settings_endpoints.py` (extends spec 037):
- `GET /settings/reminders` on a fresh firm → `source =
  "global_default"`, values match env-var defaults.
- `PUT /settings/reminders` with valid input → `source = "per_firm"`,
  values match input.
- `PUT` with SMS level not in reminder_days → 400.
- `DELETE /settings/reminders` → reverts to `source =
  "global_default"`.
- Client-role user → 403 on all three.

`tests/unit/test_reminders.py` (extend):
- `get_reminder_days(firm)` with `firm.reminder_days = "60,30,7,1"`
  → `[60, 30, 7, 1]`.
- `get_reminder_days(firm)` with `firm.reminder_days = None` → falls
  back to `settings.reminder_days` (existing behavior).
- `get_reminder_days(None)` → falls back to global (existing behavior,
  backward compat).
- Same for `get_sms_reminder_levels(firm)`.

`tests/integration/test_reminder_engine.py` (extend):
- A firm with per-firm `reminder_days = "60,30,14,7,1"` and a deadline
  60 days out → gets a 60-day reminder. A firm with NULL
  `reminder_days` and the same deadline → does not get a reminder
  (60 is not in the global `30,14,7,1`).
- A firm with `sms_reminder_levels = "14,7,1"` and a 14-day deadline
  → gets SMS. A firm with NULL → 14-day is email-only (14 not in
  global `7,1`).

## New dependencies / infra

None. Uses existing `Firm` model, existing `reminders.py` module,
existing `SettingsPage.tsx`. No new library, service, or infra choice.
The Alembic migration is a standard `ADD COLUMN` — no new ADR needed
(no new dependency/service/infra per CLAUDE.md rule 2).

## Open questions

1. **UI input format for `reminder_days`.** A comma-separated text
   field is simplest but error-prone (typos). A dynamic list of
   number inputs with add/remove buttons is nicer but more code. The
   spec leaves this to the implementer's judgment — the contract is
   the API shape, not the exact input widget.

2. **Should `reminder_recipient` also become per-firm?** Currently
   global. A firm might want reminders sent to a specific address
   (e.g. `vekil@firm.com`) instead of all staff. This is a separate
   concern — not in this spec. If needed, a follow-up spec.

3. **Validation: maximum number of reminder days?** No hard limit in
   the spec — the list is comma-separated text, and the query is a
   simple `IN` check. A firm with 20 reminder levels is unusual but
   not harmful. If abuse becomes a concern, add a max-length check
   later.
