# 032 — Portfolio analytics

Status: Done

## Problem

The existing reports endpoint (spec 018, `GET /reports`) gives basic
counts: matters by status, overdue deadlines, drafts by state. It
doesn't give the firm a portfolio-level view of their IP assets — how
many patents vs trademarks, filing trends over time, annuity fee
exposure, or deadline risk distribution. The firm needs this to make
budget decisions (how much will annuities cost next year?) and to
identify at-risk matters (patents in grace period, trademarks expiring).

## Non-goals

- **No benchmarking against other firms.** This is internal analytics,
  not competitive intelligence.
- **No predictive analytics or ML.** This is aggregation of existing
  data, not forecasting.
- **No client-facing analytics.** Staff-only; the client portal (spec
  010) shows individual matter status, not firm-wide analytics.
- **No export to Excel/PDF.** The data is viewed in-app. CSV export of
  the raw data can be a follow-up.

## Interface / contract

### New endpoint: `GET /api/analytics/portfolio`

```python
class PortfolioAnalytics(BaseModel):
    # Matters by IP type
    matters_by_ip_type: dict[str, int]
    # Matters by status
    matters_by_status: dict[str, int]
    # Filing timeline: year -> count (only years with filings)
    filings_by_year: dict[str, int]
    # Deadline risk distribution
    deadline_risk: DeadlineRiskDistribution
    # Annuity fee exposure
    annuity_exposure: AnnuityExposure

class DeadlineRiskDistribution(BaseModel):
    overdue: int          # due_date < today, status=pending
    due_within_7_days: int
    due_within_30_days: int  # excludes the 7-day window
    in_grace_period: int  # annuities past due but within 6-month grace
    completed_this_month: int
    cancelled: int

class AnnuityExposure(BaseModel):
    # Total annuity fees due in each of the next 3 calendar years
    # (from fee_schedule_entries + computed annuity deadlines)
    next_year_total: float
    next_year_count: int
    year_after_total: float
    year_after_count: int
    three_year_total: float
    three_year_count: int
    # Patents at risk (in grace period now)
    at_risk_count: int
    at_risk_total: float  # total fees for at-risk patents

@router.get("/api/analytics/portfolio", response_model=PortfolioAnalytics)
def get_portfolio_analytics(
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
):
    """Aggregate portfolio analytics for the firm. Reads patent_files,
    deadlines, annuity_payments, and fee_schedule_entries through the
    RLS-scoped session."""
```

No new tables. This endpoint aggregates data from existing tables:
- `patent_files` — matters by ip_type, status, filing year
- `deadlines` — risk distribution
- `annuity_payments` + computed annuities — fee exposure
- `fee_schedule_entries` — fee amounts (global, not RLS-scoped)

### Frontend

A new "Analiz" (Analytics) page accessible from the nav, staff-only.
Shows:

1. **Portföy özeti** (Portfolio summary) — cards with total matters,
   patents, trademarks, designs, utility models.
2. **Dosya durumları** (Matter statuses) — breakdown by status.
3. **Başvuru zaman çizelgesi** (Filing timeline) — a simple bar chart
   showing filings per year.
4. **Süre risk dağılımı** (Deadline risk) — overdue, due soon, in grace.
5. **Yıllık ücret yükü** (Annuity fee exposure) — upcoming 3-year fee
   projection with at-risk patents highlighted.

## Acceptance criteria

- [ ] `GET /api/analytics/portfolio` returns matters_by_ip_type,
  matters_by_status, filings_by_year, deadline_risk, and
  annuity_exposure.
- [ ] `matters_by_ip_type` counts all patent_files grouped by ip_type
  (null ip_type counted as "belirsiz").
- [ ] `filings_by_year` groups by the year of filing_date, excluding
  null filing_dates.
- [ ] `deadline_risk.overdue` counts deadlines with due_date < today
  and status='pending'.
- [ ] `deadline_risk.in_grace_period` counts annuity_payments with
  status='unpaid' where the annuity due_date < today but
  grace_deadline >= today (computed from filing_date + 6 months).
- [ ] `annuity_exposure.next_year_total` sums the fee_schedule_entries
  total_amount for all annuities due in the next calendar year for the
  firm's patents.
- [ ] `annuity_exposure.at_risk_count` counts patents with annuities
  currently in the grace period.
- [ ] The endpoint is staff-only (JWT auth, require_staff).
- [ ] The frontend has an "Analiz" page with portfolio summary cards,
  status breakdown, filing timeline, deadline risk, and fee exposure.
- [ ] The nav includes an "Analiz" link (staff-only).

## Test plan

`tests/integration/test_portfolio_analytics.py`:
- `test_matters_by_ip_type` — seed 3 patents, 2 trademarks, 1 design;
  verify counts.
- `test_matters_by_ip_type_includes_null` — a file with ip_type=NULL
  is counted as "belirsiz".
- `test_filings_by_year` — seed files with filing_dates in 2020, 2021,
  2021; verify {2020: 1, 2021: 2}.
- `test_filings_by_year_excludes_null_filing_date` — a file with
  filing_date=NULL is not counted.
- `test_deadline_risk_overdue` — seed an overdue deadline; verify
  overdue count.
- `test_deadline_risk_in_grace_period` — seed a patent with a past
  annuity due_date but within grace; verify in_grace_period count.
- `test_annuity_exposure_next_year` — seed a patent with an annuity
  due next year; verify the fee total matches the fee schedule.
- `test_annuity_exposure_at_risk` — seed a patent in grace period;
  verify at_risk_count and at_risk_total.
- `test_non_staff_cannot_access` — client token gets 403.
- `test_empty_firm_returns_zeros` — a fresh firm with no data returns
  all zeros and empty dicts.

## New dependencies / infra

None. No new tables, no new libraries. This is a read-only aggregation
endpoint + a frontend page.

## Open questions

- Should the filing timeline show months or years? MVP: years. Monthly
  granularity is noisy for small firms.
- Should the annuity exposure include the 25% surcharge for patents in
  the grace period? MVP: no — show the base fee. The surcharge is
  shown on the individual annuity row (spec 030).
