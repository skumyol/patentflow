# Spec 029 — Configurable Deadline Rules

Status: Implemented

## Problem

The deadline rule library (spec 023) ships 5 hardcoded rules in
`app/deadlines.py` as frozen Python dataclasses. The spec explicitly
listed "No rule editing UI" as a non-goal — rules were developer-edited
in a PR. The customer now wants to configure deadline rules themselves
through a settings UI, including adding new rules, editing offsets, and
marking rules as verified (setting `legal_source`).

## Solution

Move deadline rules from a hardcoded Python list to a per-firm
tenant-scoped database table `deadline_rule_configs`. Each firm has its
own set of rules, seeded from the 5 defaults on firm creation. The
extraction engine consults the firm's DB-backed rules instead of the
hardcoded list.

### New table: `deadline_rule_configs`

Tenant-scoped with RLS (ADR-0004). Columns:

| Column | Type | Notes |
|---|---|---|
| `id` | UUID PK | |
| `firm_id` | UUID FK → firms.id | NOT NULL |
| `rule_id` | VARCHAR(50) | Stable key, stored on Deadline.rule_id |
| `action_keyword` | TEXT | Lowercased substring matched in OCR text |
| `offset_days` | INTEGER | Statutory offset in calendar days |
| `basis` | VARCHAR(30) | `notification_date`, `publication_date`, `filing_date`, `priority_date` |
| `legal_source` | TEXT, nullable | Null = unverified (ADR-005) |
| `description_tr` | TEXT | Turkish description shown in UI |
| `is_active` | BOOLEAN | Soft-delete: inactive rules are not matched |
| `created_at` | TIMESTAMPTZ | |
| `updated_at` | TIMESTAMPTZ | |

### Seeding

Seeding is **lazy**: the 5 default rules from `app/deadlines.py` are
inserted into `deadline_rule_configs` on the firm's first
`GET /api/deadline-rules` call (the endpoint checks for existing rows
and seeds if none). This matches AC #1 ("seeded with 5 defaults on first
access"). There is no seeding hook on firm creation and no data-migration
backfill for existing firms — the first settings-page visit populates
the table.

Because extraction may run before the firm ever opens the settings UI,
`find_rule_for_firm` falls back to the hardcoded `RULES` list when the
firm has **zero** rows in `deadline_rule_configs`. Once any rows exist
(even all inactive), the DB is authoritative and the fallback does not
apply — so inactive rules are still not matched (AC #7).

### API endpoints (staff-only)

- `GET /api/deadline-rules` — list the firm's rules (all, including
  inactive).
- `POST /api/deadline-rules` — create a new rule. Validates `basis` is
  one of the allowed values. Returns 409 if `rule_id` already exists for
  this firm.
- `PATCH /api/deadline-rules/{id}` — update offset_days, description_tr,
  legal_source, action_keyword, basis, or is_active. Records audit event
  `deadline_rule.update`.
- `DELETE /api/deadline-rules/{id}` — soft-delete (sets `is_active =
  false`). Hard delete is not supported; rules that have produced
  deadlines should remain referenceable. Records audit event
  `deadline_rule.delete`.

### Extraction integration

Two new functions were added rather than modifying the existing ones (so
the hardcoded path stays non-breaking):

- `find_rule_for_firm(db, firm_id, action)` — matches an action keyword
  against the firm's active `deadline_rule_configs` rows. Falls back to
  the hardcoded `RULES` list when the firm has no rows yet (pre-seed),
  so extraction works before the settings page is ever opened.
- `get_rule_for_firm(db, firm_id, rule_id)` — looks up a rule by
  `rule_id` for explainability. Falls back to the hardcoded `RULES` list
  when the DB lookup returns nothing (for deadlines created before the
  migration).

The original `find_rule(action)` and `get_rule_by_id(rule_id)` are
unchanged — they remain the hardcoded-only path used when no DB session
is available.

`create_deadline_from_extraction` accepts optional `db` and `firm_id`
keyword arguments; when both are provided it calls `find_rule_for_firm`,
otherwise it falls back to the hardcoded `find_rule`.

### Backward compatibility

- The `RULES` list in `app/deadlines.py` remains as the seed source and
  as the pre-seed fallback for `find_rule_for_firm` / `get_rule_for_firm`.
- Existing deadlines with `rule_id` values are unaffected — the rule_id
  is a stable string key stored on the deadline, not a FK.
- `get_rule_for_firm` falls back to the hardcoded `RULES` list when the
  DB-backed lookup returns nothing (for deadlines created before the
  migration).

## Acceptance Criteria

1. `GET /api/deadline-rules` returns the firm's rules, seeded with 5
   defaults on first access.
2. `POST /api/deadline-rules` creates a new rule; 409 on duplicate
   `rule_id`.
3. `PATCH /api/deadline-rules/{id}` updates fields and records audit.
4. `DELETE /api/deadline-rules/{id}` soft-deletes (is_active=false).
5. Extraction engine uses DB-backed rules, not the hardcoded list.
6. Rules created by the firm are immediately used in extraction.
7. Inactive rules are not matched by `find_rule`.
8. All endpoints are staff-only (JWT auth, require_staff).
9. RLS policies enforce tenant isolation.
