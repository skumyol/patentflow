"""Portfolio analytics router (spec 032).

Read-only aggregation endpoint giving the firm a portfolio-level view:
matters by IP type/status, filing timeline, deadline risk distribution,
and annuity fee exposure. No new tables — aggregates existing data
through the RLS-scoped session.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import AnnuityPayment, Deadline, FeeScheduleEntry, PatentFile
from app.routers.annuities import (
    _ANNUNITY_END_YEAR,
    _ANNUNITY_START_YEAR,
    _GRACE_PERIOD_MONTHS,
    _PRE_2017_CUTOFF,
    _add_months,
    _add_years,
)
from app.schemas import (
    AnnuityExposure,
    DeadlineRiskDistribution,
    PortfolioAnalytics,
)
from app.security import CurrentUser, require_staff

router = APIRouter(tags=["analytics"])


@router.get("/api/analytics/portfolio", response_model=PortfolioAnalytics)
def get_portfolio_analytics(
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
) -> PortfolioAnalytics:
    today = datetime.now(UTC).date()

    # --- Matters by IP type ---
    ip_rows = (
        db.query(PatentFile.ip_type, func.count(PatentFile.id))
        .group_by(PatentFile.ip_type)
        .all()
    )
    matters_by_ip_type: dict[str, int] = {}
    for ip_type, count in ip_rows:
        key = ip_type if ip_type else "belirsiz"
        matters_by_ip_type[key] = matters_by_ip_type.get(key, 0) + (count or 0)

    # --- Matters by status ---
    status_rows = (
        db.query(PatentFile.status, func.count(PatentFile.id))
        .group_by(PatentFile.status)
        .all()
    )
    matters_by_status = {s: (c or 0) for s, c in status_rows}

    # --- Filings by year ---
    filing_rows = (
        db.query(PatentFile.filing_date)
        .filter(PatentFile.filing_date.isnot(None))
        .all()
    )
    filings_by_year: dict[str, int] = {}
    for (fd,) in filing_rows:
        if fd:
            year = str(fd.year)
            filings_by_year[year] = filings_by_year.get(year, 0) + 1

    # --- Deadline risk distribution ---
    overdue = (
        db.query(func.count(Deadline.id))
        .filter(Deadline.due_date < today, Deadline.status == "pending")
        .scalar()
    ) or 0
    seven_days = today + timedelta(days=7)
    thirty_days = today + timedelta(days=30)
    due_within_7 = (
        db.query(func.count(Deadline.id))
        .filter(
            Deadline.due_date >= today,
            Deadline.due_date <= seven_days,
            Deadline.status == "pending",
        )
        .scalar()
    ) or 0
    due_within_30 = (
        db.query(func.count(Deadline.id))
        .filter(
            Deadline.due_date > seven_days,
            Deadline.due_date <= thirty_days,
            Deadline.status == "pending",
        )
        .scalar()
    ) or 0
    cancelled = (
        db.query(func.count(Deadline.id))
        .filter(Deadline.status == "cancelled")
        .scalar()
    ) or 0

    # --- Annuity exposure ---
    # Get all patents with filing_date to compute annuities.
    patents = (
        db.query(PatentFile)
        .filter(
            PatentFile.ip_type == "patent",
            PatentFile.filing_date.isnot(None),
        )
        .all()
    )
    # Batch-load payments only for relevant patents (avoids loading all)
    patent_ids = [p.id for p in patents if p.filing_date and p.filing_date >= _PRE_2017_CUTOFF]
    paid_annuities = {
        (p.file_id, p.annuity_year)
        for p in (
            db.query(AnnuityPayment)
            .filter(AnnuityPayment.file_id.in_(patent_ids))
            .all()
            if patent_ids else []
        )
    }

    # Batch-load fees for all annuity years (avoids N+1 per-year queries)
    from app.routers.annuities import _load_fees_batch
    fees = _load_fees_batch(db, range(_ANNUNITY_START_YEAR, _ANNUNITY_END_YEAR + 1), today)

    next_year = today.year + 1
    year_after = today.year + 2
    three_year = today.year + 3

    next_year_total = 0.0
    next_year_count = 0
    year_after_total = 0.0
    year_after_count = 0
    three_year_total = 0.0
    three_year_count = 0
    at_risk_count = 0
    at_risk_total = 0.0

    for patent in patents:
        fd = patent.filing_date
        if fd is None or fd < _PRE_2017_CUTOFF:
            continue
        for year in range(_ANNUNITY_START_YEAR, _ANNUNITY_END_YEAR + 1):
            due = _add_years(fd, year)
            grace = _add_months(due, _GRACE_PERIOD_MONTHS)
            annuity_year = due.year

            # Skip if already paid
            if (patent.id, year) in paid_annuities:
                continue

            fee = fees.get(year)
            if fee is None:
                continue

            # At risk: past due but within grace
            if due < today <= grace:
                at_risk_count += 1
                at_risk_total += fee

            # Fee exposure by year
            if annuity_year == next_year:
                next_year_total += fee
                next_year_count += 1
            elif annuity_year == year_after:
                year_after_total += fee
                year_after_count += 1
            elif annuity_year == three_year:
                three_year_total += fee
                three_year_count += 1

    # In-grace-period count (same as at_risk but counted for deadline_risk)
    in_grace = at_risk_count

    return PortfolioAnalytics(
        matters_by_ip_type=matters_by_ip_type,
        matters_by_status=matters_by_status,
        filings_by_year=filings_by_year,
        deadline_risk=DeadlineRiskDistribution(
            overdue=overdue,
            due_within_7_days=due_within_7,
            due_within_30_days=due_within_30,
            in_grace_period=in_grace,
            completed_this_month=0,
            cancelled=cancelled,
        ),
        annuity_exposure=AnnuityExposure(
            next_year_total=next_year_total,
            next_year_count=next_year_count,
            year_after_total=year_after_total,
            year_after_count=year_after_count,
            three_year_total=three_year_total,
            three_year_count=three_year_count,
            at_risk_count=at_risk_count,
            at_risk_total=at_risk_total,
        ),
    )
