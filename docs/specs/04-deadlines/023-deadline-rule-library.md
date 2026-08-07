# 023 — Deadline rule library, explainability, and review queue

Status: Done

## Problem

ADR-005 decided that deadline rules live as data (not branching code), that
every rule carries a `legal_source` (null = unverified → `needs_review`), and
that a calculated date can only be changed with a written reason. None of
that was built: `extraction.py` uses inline regex with no rule lookup, the
`Deadline` model has no `rule_id`/`basis_date`/`offset_days`/`confidence`
columns, and there is no review queue for unverified-rule deadlines. A
suggested deadline today is indistinguishable from a manually entered one —
no rule, no basis, no confidence, and no way to filter "the things the
engine guessed at" from "the things a human typed in."

This spec implements the three coupled pieces of ADR-005 together: the rule
library, the explainability fields on `Deadline`, and the review queue that
unverified rules feed into. They are one spec because each is useless without
the other two — rules without explainability can't be reviewed, and a review
queue with nothing feeding it is an empty page.

## Non-goals

- **No LLM-assisted extraction validation.** Regex/rule-based only, same as
  spec 004. An LLM verification pass is an evidence-gated addition, not this.
- **No fee-dependent extensions or restoration periods.** ADR-005 explicitly
  flags these as not fitting the flat offset shape. They need a richer rule
  structure and a separate spec when real samples justify it.
- **No reminder emails.** Blocked on email infrastructure (spec 020, not
  written). In-app urgency alerts are spec 022, a separate frontend-only spec.
- **No rule editing UI.** Rules are data in `app/deadlines.py`, edited by a
  developer in a PR. ADR-005's "attorney can read and correct them without
  reading Python" is satisfied by the data being readable, not by a UI —
  a rule-editing admin panel is out of scope until there's a second firm.
- **No re-extraction of existing deadlines.** Deadlines already in the
  database keep their current shape; the new columns are nullable and
  backfill is not part of this spec. Old deadlines have `rule_id = NULL`,
  `confidence = NULL`, and keep their existing `status`.

## Interface / contract

### Rule library — `app/deadlines.py` (new module)

```python
from dataclasses import dataclass

@dataclass
class DeadlineRule:
    rule_id: str           # stable key, stored on Deadline.rule_id
    action_keyword: str    # lowercased substring matched in OCR text
    offset_days: int       # statutory offset in calendar days
    basis: str             # "notification_date" | "publication_date"
                           # | "filing_date" | "priority_date"
    legal_source: str | None   # null = unverified (ADR-005)
    description_tr: str    # Turkish, shown in explainability UI

RULES: list[DeadlineRule] = [
    DeadlineRule("itiraz",            "itiraz",            180, "publication_date", None, "Yayına karşı itiraz süresi (6 ay)"),
    DeadlineRule("cevap",             "cevap",              90, "notification_date", None, "Tebligata karşı cevap süresi (3 ay)"),
    DeadlineRule("eksiklik_giderme",  "eksiklik giderme",   60, "notification_date", None, "Eksik evrak giderme süresi (2 ay)"),
    DeadlineRule("inceleme_talebi",   "inceleme talebi",  1095, "filing_date",       None, "İnceleme talebi süresi (3 yıl)"),
    DeadlineRule("arastirma_talebi",  "araştırma talebi",  450, "priority_date",     None, "Araştırma talebi süresi (15 ay)"),
]

def find_rule(action: str | None) -> DeadlineRule | None: ...
```

All five rules ship with `legal_source = None` (unverified), per ADR-005
point 3. The `offset_days` are calendar-day approximations (months = 30
days, years = 365 days) — the exact value doesn't matter for an unverified
rule because every deadline it produces lands in the review queue anyway.

### Deadline model — new columns on `deadlines`

```python
class Deadline(Base):
    # ... existing columns unchanged ...
    rule_id: Mapped[str | None] = mapped_column(String(50), nullable=True)
    basis_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    offset_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    confidence: Mapped[str | None] = mapped_column(String(20), nullable=True)
    previous_due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
```

| Column | Purpose |
|---|---|
| `rule_id` | Which rule produced this deadline (`NULL` = manual or text-explicit, no rule applied) |
| `basis_date` | The date the offset was calculated from (the notification/publication/filing/priority date) |
| `offset_days` | The offset applied to `basis_date` to get `due_date` |
| `confidence` | `"high"` (verified rule), `"medium"` (text-explicit), `"low"` (unverified rule) |
| `previous_due_date` | The prior `due_date` when an override changes it, for audit trail |

All nullable so existing rows are unaffected. The `deadlines` table already
has RLS (ADR-0004) — no new policy needed, just `ALTER TABLE ... ADD COLUMN`.

### Deadline status — new allowed value

```python
DeadlineStatus = Literal["pending", "needs_review", "completed", "cancelled"]
```

`needs_review` is the status for deadlines produced by an unverified rule
(ADR-005 point 2). It is distinct from `pending`: a `needs_review` deadline
is not yet "live" — it doesn't appear in the normal deadlines list, only in
the review queue, until a human approves it.

### Extraction integration — `create_deadline_from_extraction`

The existing function in `extraction.py` gains rule-library lookup. The
decision tree:

1. **`parsed.action` matches a rule** AND **`parsed.deadline_days` is None**
   (text gives the action but not the period): use the rule's offset. Basis
   date comes from `parsed.dates` (most recent) or the file's
   `filing_date`/`priority_date` if the rule's `basis` requires it. Status =
   `needs_review` if `rule.legal_source is None`, else `pending`. Confidence
   = `low` (unverified) or `high` (verified).

2. **`parsed.deadline_days` is present** (text explicitly states the period):
   use the extracted days + most recent extracted date, same as today. No
   rule applied (`rule_id = NULL`). Status = `pending`. Confidence =
   `medium` (the text said it, but OCR can misread).

3. **Neither**: no deadline created (unchanged).

### Review queue — `GET /deadlines/review` (staff only)

```python
@router.get("/deadlines/review", response_model=list[DeadlineReviewOut])
def list_review_queue(
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
): ...
```

Returns deadlines with `status = "needs_review"`, joined to `patent_files`
for context, soonest `due_date` first. Same RLS-scoped query pattern as
`GET /deadlines` (spec 009) — no `firm_id` filter in the query body.

`DeadlineReviewOut` extends `DeadlineWithFileOut` with the explainability
fields:

```python
class DeadlineReviewOut(DeadlineWithFileOut):
    rule_id: str | None
    basis_date: date | None
    offset_days: int | None
    confidence: str | None
    rule_description_tr: str | None   # looked up from RULES by rule_id
```

### Approve a reviewed deadline — `POST /deadlines/{id}/approve` (staff only)

```python
class DeadlineApprove(BaseModel):
    due_date: date | None = None   # optional override of the suggested date

@router.post("/deadlines/{deadline_id}/approve", response_model=DeadlineOut)
def approve_deadline(
    deadline_id: uuid.UUID,
    body: DeadlineApprove,
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
): ...
```

Moves `needs_review` → `pending`. If `body.due_date` is provided and differs
from the current `due_date`, the current `due_date` is saved to
`previous_due_date` before the update. Records a `deadline.approve` audit
event with `{"previous_due_date": ..., "new_due_date": ...}` in metadata.

404 if the deadline doesn't exist (RLS makes a cross-firm id a 404). 409 if
the deadline's status is not `needs_review` (approving an already-live
deadline is a no-op that should be rejected, not silently succeed).

### Override with reason — `PATCH /deadlines/{id}` (extended)

The existing `PATCH /deadlines/{id}` (spec 013) is extended: when `due_date`
is changed AND the deadline has a non-null `rule_id`, a `reason` field is
required in the body.

```python
class DeadlineUpdate(BaseModel):
    deadline_type: str | None = None
    due_date: date | None = None
    description: str | None = None
    status: DeadlineStatus | None = None
    reason: str | None = None   # required when overriding a rule-derived due_date
```

If `due_date` is changed on a rule-derived deadline and `reason` is None or
empty, return 422 with a clear message. When the override is valid, the
previous `due_date` is saved to `previous_due_date`, and the audit event
action is `deadline.override` (not `deadline.update`) with
`{"previous_due_date": ..., "new_due_date": ..., "reason": body.reason}` in
metadata. This is ADR-005 point 4.

Manual deadlines (`rule_id = NULL`) are unaffected — `reason` is not
required, and the audit action stays `deadline.update`.

### Frontend

- **Review queue page** (`/süreler/inceleme`, linked from the Süreler page
  header when the queue is non-empty): lists `needs_review` deadlines with
  their rule, basis date, offset, and confidence. Each row has "Onayla"
  (approve) and "Onayla + Tarih Değiştir" (approve with date override)
  actions. The rule description is shown in Turkish.
- **Explainability on the file detail page**: a rule-derived deadline shows
  its rule, basis date, and offset below the due date, with a "Doğrulanmamış
  kural" (unverified rule) badge when `confidence = "low"`.
- **Süreler page**: `needs_review` deadlines are excluded from the normal
  list (they are not live yet). A counter badge on the "İnceme" link shows
  the queue size.

## Acceptance criteria

- [ ] `app/deadlines.py` exports `RULES` with 5 rules, all with
      `legal_source = None`, and `find_rule()` that matches by action keyword.
- [ ] `create_deadline_from_extraction` uses the rule library: when the
      extracted action matches a rule and no explicit `deadline_days` is
      present, the deadline is created with `rule_id`, `basis_date`,
      `offset_days`, `confidence = "low"`, and `status = "needs_review"`.
- [ ] When `deadline_days` is present in the text, the deadline is created
      with `rule_id = NULL`, `confidence = "medium"`, `status = "pending"`
      (unchanged behaviour, now with confidence stamped).
- [ ] `GET /deadlines/review` returns only `needs_review` deadlines, joined
      to their file, with explainability fields. A client token gets 403.
- [ ] `POST /deadlines/{id}/approve` moves `needs_review` → `pending`,
      saves `previous_due_date` if the date was overridden, and records a
      `deadline.approve` audit event. Returns 409 if the deadline is not
      `needs_review`.
- [ ] `PATCH /deadlines/{id}` with a `due_date` change on a rule-derived
      deadline (`rule_id` is not null) requires `reason`; without it returns
      422. With it, saves `previous_due_date` and records a
      `deadline.override` audit event.
- [ ] Manual deadlines (`rule_id = NULL`) are unaffected by the reason
      requirement — `PATCH` works as before, audit action stays
      `deadline.update`.
- [ ] The review queue page shows only `needs_review` deadlines with their
      rule/basis/offset/confidence, and the approve actions work.
- [ ] The file detail page shows explainability for rule-derived deadlines,
      with an "unverified rule" badge for `confidence = "low"`.
- [ ] Existing deadlines (pre-migration) are unaffected: `rule_id = NULL`,
      `confidence = NULL`, status unchanged.

## Test plan

`tests/unit/test_rule_library.py`:
- `test_find_rule_matches_by_action_keyword` — "itiraz" → itiraz rule, "cevap"
  → cevap rule, unknown action → None.
- `test_all_rules_ship_unverified` — every rule in `RULES` has
  `legal_source = None`.

`tests/unit/test_extraction.py` (extend existing):
- `test_rule_derived_deadline_gets_needs_review` — action matches a rule, no
  explicit `deadline_days` → deadline has `rule_id`, `basis_date`,
  `offset_days`, `confidence = "low"`, `status = "needs_review"`.
- `test_text_explicit_deadline_stays_pending` — `deadline_days` present →
  `rule_id = NULL`, `confidence = "medium"`, `status = "pending"`.

`tests/integration/test_deadlines.py` (extend existing):
- `test_review_queue_returns_only_needs_review` — create 2 deadlines (one
  `needs_review`, one `pending`), assert only the `needs_review` one appears.
- `test_review_queue_denied_for_client` — client token gets 403.
- `test_approve_moves_needs_review_to_pending` — approve a `needs_review`
  deadline, assert status is now `pending` and an audit event was recorded.
- `test_approve_with_date_override_saves_previous` — approve with a different
  `due_date`, assert `previous_due_date` is set and audit metadata has both
  dates.
- `test_approve_rejects_non_review_deadline` — approve a `pending` deadline
  → 409.
- `test_override_requires_reason_for_rule_derived` — `PATCH` a rule-derived
  deadline's `due_date` without `reason` → 422.
- `test_override_with_reason_saves_previous_and_audits` — `PATCH` with
  `reason` → `previous_due_date` set, audit action is `deadline.override`.
- `test_manual_deadline_override_does_not_require_reason` — `PATCH` a manual
  deadline's `due_date` without `reason` → 200, audit action is
  `deadline.update`.

## New dependencies / infra

None. The rule library is a Python dataclass + list. The migration adds
nullable columns to an existing RLS-protected table. No new library, service,
or infra choice — no ADR needed.

## Resolved questions

- **Basis date fallback.** When a rule's `basis` is `publication_date` or
  `notification_date` but the extracted dates don't include it (OCR didn't
  find that specific date), **no rule-derived deadline is created.** The
  extraction still returns the action for manual follow-up. A deadline
  computed from the wrong basis date is worse than no deadline.
- **`filing_date` / `priority_date` as basis.** `create_deadline_from_extraction`
  gains an optional `file: PatentFile` parameter for basis-date lookup. The
  task caller already has the file object, so it passes it in.
