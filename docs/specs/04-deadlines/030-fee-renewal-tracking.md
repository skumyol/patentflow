# 030 — Fee/renewal tracking

Status: Draft (pending approval)

## Problem

PatentFlow tracks prosecution deadlines (itiraz, cevap, etc.) but not
annuity/renewal fees — the recurring annual payments that keep a patent
in force for its 20-year term. If a firm's client misses an annuity,
the patent lapses. TÜRKPATENT sends reminder emails (since Jan 2023),
but these are not guaranteed legal notification and do not replace
independent docketing. The roadmap listed this as "blocked on
attorney-verified rules," but the rules are statute (Law 6769 Arts.
101/104/105) and the 2026 fee tariff is published — this is
spec-ready, not research-blocked.

Spec 023 explicitly listed "No fee-dependent extensions or restoration
periods" as a non-goal because they "need a richer rule structure" than
the flat `offset_days` model. This spec provides that richer structure.

## Non-goals

- **No automated TÜRKPATENT fee scraping.** The research doc (§6) outlines
  a versioned ingestion pipeline, but that is a separate spec. MVP seeds
  the 2026 fee amounts manually; future tariffs are entered by staff.
- **No online payment.** PatentFlow records that a payment was made; it
  does not pay TÜRKPATENT. Payment happens via EPATS by the operator.
- **No pre-2017 Decree-Law-551 support.** Applications filed before
  10 Jan 2017 have different annuity start rules (2nd year vs 3rd).
  MVP handles Law 6769 applications only; pre-2017 files are flagged
  but not auto-computed. (Attorney sign-off needed for the old rules.)
- **No EP validation annuities.** EP patents validated in Türkiye have
  annuities running from the EPC Art. 86(2) date with different timing.
  Out of scope for MVP — these are a small minority and need the
  conditional-extension logic from §1.4.1 of the research doc.
- **No restoration/recovery workflow.** The 2-month recovery window
  after lapse publication (1.5× fee) is documented but not automated.
  MVP shows the lapse risk; the recovery process is manual.
- **No utility model annuities.** Utility models have a 10-year term
  with the same annuity structure but different fee tiers. MVP handles
  patents only; utility models are a straightforward extension later.

## Interface / contract

### New table: `fee_schedule_entries` (global, not tenant-scoped)

Fee amounts are statutory reference data, not tenant data. This table
is **not** covered by RLS — every firm sees the same TÜRKPATENT fees.

```python
class FeeScheduleEntry(Base):
    __tablename__ = "fee_schedule_entries"

    id: Mapped[uuid.UUID] = _uuid_pk()
    fee_code: Mapped[str] = mapped_column(String(20), nullable=False)
    # e.g. "01.01.23" = 3rd-year annuity, "01.01.01" = application fee
    description_tr: Mapped[str] = mapped_column(Text, nullable=False)
    # The annuity year this fee applies to, or NULL for non-annuity fees.
    annuity_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    base_amount: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    vat_amount: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False, default=0)
    statutory_charge: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False, default=0)
    total_amount: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="TRY")
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    # NULL = currently in effect
    source_description: Mapped[str | None] = mapped_column(Text)
    # e.g. "2026 Ücret Tarifesi, Resmi Gazete 31 Dec 2025"
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
```

Unique constraint on `(fee_code, effective_from)` — a fee code has at
most one active amount at any point in time.

### New table: `annuity_payments` (tenant-scoped, RLS)

Records that an annuity was paid for a specific patent. Tenant-scoped
via `firm_id`, covered by RLS (ADR-0004).

```python
class AnnuityPayment(Base):
    __tablename__ = "annuity_payments"

    id: Mapped[uuid.UUID] = _uuid_pk()
    firm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("firms.id"), nullable=False
    )
    file_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("patent_files.id", ondelete="CASCADE"),
        nullable=False,
    )
    annuity_year: Mapped[int] = mapped_column(Integer, nullable=False)
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    # The original annuity due date (filing_date + N years)
    paid_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    # NULL = not yet paid
    paid_amount: Mapped[float | None] = mapped_column(Numeric(12, 2))
    # The actual amount paid (may include surcharge if late)
    is_grace_period: Mapped[bool] = mapped_column(default=False)
    # True if paid during the 6-month grace window
    status: Mapped[str] = mapped_column(
        String(20), default="unpaid", server_default="unpaid"
    )
    # unpaid | paid | lapsed | recovered
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
```

Unique constraint on `(file_id, annuity_year)` — one record per
annuity year per patent.

### Annuity deadline computation

Annuity deadlines are **computed**, not stored as rows in `deadlines`.
The computation is pure date arithmetic from `PatentFile.filing_date`:

```
annuity_year_n_due = filing_date + n years
grace_deadline = annuity_year_n_due + 6 months
```

Annuities start at year 3 (for Law 6769 applications, filed on/after
10 Jan 2017). Years 1-2 have no annuity. The patent term is 20 years,
so annuity years are 3 through 20 (18 payments).

A patent with `filing_date = NULL` cannot have computed annuities —
the endpoint returns an empty list with a warning.

### API endpoints (staff-only)

#### `GET /api/annuities` — list upcoming annuities for the firm

```python
class AnnuityOut(BaseModel):
    file_id: uuid.UUID
    application_no: str
    file_title: str | None
    filing_date: date
    annuity_year: int
    due_date: date
    grace_deadline: date
    fee_total: float | None     # from fee_schedule_entries, None if no matching tariff
    is_overdue: bool             # due_date < today and not paid
    is_in_grace: bool            # today > due_date and today <= grace_deadline and not paid
    status: str                  # unpaid | paid | lapsed

@router.get("/api/annuities", response_model=list[AnnuityOut])
def list_annuities(
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
    years_ahead: int = Query(default=3, ge=1, le=20),
):
    """List annuities due within `years_ahead` years for the firm's
    patents (ip_type = 'patent', filing_date not null)."""
```

Returns one row per (patent, annuity_year) where the annuity due date
falls within `years_ahead` years from today. Sorted by due_date
ascending. Paid annuities are included with `status = "paid"` so the
UI can show payment history.

#### `POST /api/annuities/{file_id}/{annuity_year}/pay` — record payment

```python
class AnnuityPay(BaseModel):
    paid_date: date
    paid_amount: float
    is_grace_period: bool = False

@router.post("/api/annuities/{file_id}/{annuity_year}/pay",
             response_model=AnnuityPaymentOut)
def record_annuity_payment(
    file_id: uuid.UUID,
    annuity_year: int,
    body: AnnuityPay,
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
):
    """Record that an annuity was paid. Creates the annuity_payments row
    if it doesn't exist, or updates it if it does. Records an
    `annuity.pay` audit event."""
```

404 if the file doesn't exist or isn't a patent. 422 if
`annuity_year < 3` or `annuity_year > 20`.

#### `GET /api/annuities/{file_id}` — annuity history for one patent

Returns all annuity_payment rows for a patent, plus the computed
upcoming annuities (unpaid years through year 20).

#### `GET /api/fee-schedule` — list the active fee schedule

```python
@router.get("/api/fee-schedule", response_model=list[FeeScheduleEntryOut])
def list_fee_schedule(
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
):
    """List the currently active fee schedule entries (effective_to IS NULL
    or effective_to >= today)."""
```

#### `POST /api/fee-schedule` — add or update a fee schedule entry (admin)

```python
class FeeScheduleEntryCreate(BaseModel):
    fee_code: str
    description_tr: str
    annuity_year: int | None = None
    base_amount: float
    vat_amount: float = 0
    statutory_charge: float = 0
    total_amount: float
    effective_from: date
    source_description: str | None = None

@router.post("/api/fee-schedule", response_model=FeeScheduleEntryOut,
             status_code=201)
def create_fee_schedule_entry(
    body: FeeScheduleEntryCreate,
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
):
    """Add a new fee schedule entry. If an entry with the same fee_code
    is currently active, it is closed (effective_to = body.effective_from
    - 1 day) before the new one takes effect. Records a `fee_schedule.update`
    audit event."""
```

### Frontend

- **Süreler page**: a "Yıllık ücretler" (annuities) section below the
  existing deadline groups, showing upcoming annuities with fee amounts
  and overdue/grace indicators. Each row links to the file detail page.
- **File detail page**: for patents (`ip_type = "patent"`), an annuity
  timeline showing years 3-20, paid/unpaid status, due dates, and a
  "Ödeme kaydet" (record payment) action.
- **Settings page**: a "Ücret tarifesi" (fee schedule) section showing
  the active fee table, with an add-entry form for new tariff periods.

### Seeding

The 2026 fee tariff is seeded via a data migration that inserts
`fee_schedule_entries` for annuity years 3-20 using the tiered amounts:

| Years | 2026 fee (TRY) |
|---|---|
| 3 | 270 |
| 4-6 | 540 |
| 7-9 | 810 |
| 10-12 | 1,620 |
| 13-15 | 2,160 |
| 16-20 | 3,240 |

All with `effective_from = 2026-01-01`, `effective_to = NULL`,
`source_description = "2026 Ücret Tarifesi, Resmi Gazete 31 Dec 2025"`.

## Acceptance criteria

- [ ] `GET /api/annuities` returns computed annuity deadlines for the
  firm's patents, with due dates, grace deadlines, and fee amounts from
  the active fee schedule.
- [ ] Annuities are computed from `filing_date + N years` for years 3-20.
  Patents with `filing_date = NULL` return no annuities.
- [ ] `is_overdue` is true when `due_date < today` and `status = unpaid`.
  `is_in_grace` is true when `due_date < today <= grace_deadline` and
  `status = unpaid`.
- [ ] `POST /api/annuities/{file_id}/{annuity_year}/pay` records a
  payment, sets `status = paid`, and creates an `annuity.pay` audit
  event with the payment details in metadata.
- [ ] `GET /api/fee-schedule` returns the active fee entries.
- [ ] `POST /api/fee-schedule` adds a new entry and closes the previous
  active entry for the same `fee_code` (sets `effective_to`).
- [ ] The 2026 fee tariff is seeded by a data migration (annuity years
  3-20, tiered amounts per the table above).
- [ ] All annuity endpoints are staff-only (JWT auth, require_staff).
- [ ] `annuity_payments` is tenant-scoped and covered by RLS.
  `fee_schedule_entries` is global (not tenant-scoped, no RLS).
- [ ] The Süreler page shows an "Yıllık ücretler" section with upcoming
  annuities, fees, and overdue/grace badges.
- [ ] The file detail page shows an annuity timeline for patents with a
  "Ödeme kaydet" action.
- [ ] The settings page shows the active fee schedule with an add form.

## Test plan

`tests/integration/test_annuities.py`:
- `test_list_annuities_computes_from_filing_date` — a patent filed
  2020-06-15 has its 3rd annuity due 2023-06-15, 4th due 2024-06-15,
  etc. Verify due_date and grace_deadline (due + 6 months).
- `test_list_annuities_excludes_non_patents` — a trademark file returns
  no annuities.
- `test_list_annuities_excludes_null_filing_date` — a patent with
  `filing_date = NULL` returns no annuities.
- `test_list_annuities_shows_fee_from_schedule` — the fee_total matches
  the active fee_schedule_entries row for that annuity year.
- `test_list_annuities_overdue_and_grace_flags` — seed a patent with a
  past annuity; verify `is_overdue` when past due_date, `is_in_grace`
  when between due_date and grace_deadline.
- `test_record_payment_sets_paid_and_audits` — POST a payment, verify
  status = paid and an `annuity.pay` audit event exists.
- `test_record_payment_404_for_non_patent` — POST to a trademark file
  returns 404.
- `test_record_payment_422_for_invalid_year` — POST with annuity_year =
  2 or 21 returns 422.
- `test_fee_schedule_list_returns_active` — seed two entries for the
  same fee_code with different effective_from dates; verify only the
  active one is returned.
- `test_fee_schedule_create_closes_previous` — create a new entry for
  an existing fee_code; verify the old entry's effective_to is set.
- `test_rls_isolation` — Firm A's annuity_payments are not visible to
  Firm B.
- `test_non_staff_cannot_access` — client token gets 403 on all
  annuity endpoints.

## New dependencies / infra

None. The annuity computation is pure date arithmetic. The fee schedule
is a standard CRUD table. No new library, service, or infra choice —
no ADR needed.

## Open questions

- **Pre-2017 applications:** should the spec flag files with
  `filing_date < 2017-01-10` with a warning ("annuity start may differ
  under Decree-Law 551") rather than computing them? MVP answer: yes,
  flag but don't compute — attorney sign-off needed for the old rules.
- **Fee schedule admin:** should `POST /api/fee-schedule` be
  restricted to a super-admin role, or is any staff member allowed to
  edit fees? MVP: any staff member (same as deadline rules). The audit
  trail is the safety net.
- **Surcharge computation:** the 25% grace-period surcharge formula
  (`total + 25% × (total − statutory_charge)`) is documented but not
  automated in MVP. Should the UI show the surcharge amount when a
  payment is recorded during the grace period? Yes — computed for
  display, not enforced.
