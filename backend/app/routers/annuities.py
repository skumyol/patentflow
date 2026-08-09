"""Annuities router (spec 030).

Patent annuity/renewal fee tracking. Annuity deadlines are computed from
filing_date (year 3 through 20), not stored as rows in the deadlines
table. Fee amounts come from the global fee_schedule_entries table.
Payments are recorded in annuity_payments (tenant-scoped, RLS).
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.audit import record_audit
from app.core.database import get_db
from app.models import AnnuityPayment, FeeScheduleEntry, PatentFile
from app.schemas import (
    AnnuityOut,
    AnnuityPay,
    AnnuityPaymentOut,
)
from app.security import CurrentUser, require_staff

router = APIRouter(tags=["annuities"])

# Annuity years for Law 6769 applications (filed on/after 10 Jan 2017).
# Years 1-2 have no annuity; years 3-20 are the 18 payable annuities.
_ANNUNITY_START_YEAR = 3
_ANNUNITY_END_YEAR = 20
_GRACE_PERIOD_MONTHS = 6
_PRE_2017_CUTOFF = date(2017, 1, 10)


def _add_years(d: date, years: int) -> date:
    """Add years to a date, clamping Feb 29 to Feb 28 in non-leap years."""
    try:
        return d.replace(year=d.year + years)
    except ValueError:
        # Feb 29 in a leap year -> Feb 28 in a non-leap target year
        return d.replace(year=d.year + years, day=28)


def _add_months(d: date, months: int) -> date:
    """Add months to a date, clamping the day to the last day of the month."""
    month = d.month - 1 + months
    year = d.year + month // 12
    month = month % 12 + 1
    import calendar

    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(d.day, last_day))


def _fee_for_year(db: Session, annuity_year: int, on_date: date) -> float | None:
    """Look up the active fee for an annuity year on a given date."""
    entry = (
        db.query(FeeScheduleEntry)
        .filter(
            FeeScheduleEntry.annuity_year == annuity_year,
            FeeScheduleEntry.effective_from <= on_date,
        )
        .filter(
            (FeeScheduleEntry.effective_to.is_(None))
            | (FeeScheduleEntry.effective_to >= on_date)
        )
        .order_by(FeeScheduleEntry.effective_from.desc())
        .first()
    )
    return float(entry.total_amount) if entry else None


def _load_fees_batch(
    db: Session, years: range, on_date: date
) -> dict[int, float]:
    """Load fees for multiple annuity years in a single query.

    Returns {annuity_year: total_amount}. Replaces the per-year
    _fee_for_year calls that caused N+1 queries (18 years × N patents).
    """
    entries = (
        db.query(FeeScheduleEntry)
        .filter(
            FeeScheduleEntry.annuity_year.in_(list(years)),
            FeeScheduleEntry.effective_from <= on_date,
        )
        .filter(
            (FeeScheduleEntry.effective_to.is_(None))
            | (FeeScheduleEntry.effective_to >= on_date)
        )
        .order_by(FeeScheduleEntry.annuity_year, FeeScheduleEntry.effective_from.desc())
        .all()
    )
    # Keep only the most recent effective_from per annuity_year
    fees: dict[int, float] = {}
    for entry in entries:
        if entry.annuity_year not in fees:
            fees[entry.annuity_year] = float(entry.total_amount)
    return fees


def _build_annuity_out(
    file: PatentFile,
    annuity_year: int,
    today: date,
    fee_total: float | None,
    payment: AnnuityPayment | None,
) -> AnnuityOut:
    due_date = _add_years(file.filing_date, annuity_year)
    grace_deadline = _add_months(due_date, _GRACE_PERIOD_MONTHS)
    pay_status = payment.status if payment else "unpaid"
    is_overdue = due_date < today and pay_status == "unpaid"
    is_in_grace = (
        due_date < today <= grace_deadline and pay_status == "unpaid"
    )
    return AnnuityOut(
        file_id=file.id,
        application_no=file.application_no,
        file_title=file.title,
        filing_date=file.filing_date,
        annuity_year=annuity_year,
        due_date=due_date,
        grace_deadline=grace_deadline,
        fee_total=fee_total,
        is_overdue=is_overdue,
        is_in_grace=is_in_grace,
        status=pay_status,
        paid_date=payment.paid_date if payment else None,
        paid_amount=float(payment.paid_amount) if payment and payment.paid_amount else None,
    )


@router.get("/api/annuities", response_model=list[AnnuityOut])
def list_annuities(
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
    years_ahead: int = Query(default=3, ge=1, le=20),
) -> list[AnnuityOut]:
    """List annuities due within `years_ahead` years for the firm's patents.

    Only patents (ip_type = 'patent') with a non-null filing_date are
    included. Returns one row per (patent, annuity_year) where the due
    date falls within the window. Paid annuities are included so the UI
    can show payment history.
    """
    today = datetime.now(UTC).date()
    window_end = _add_years(today, years_ahead)

    files = (
        db.query(PatentFile)
        .filter(
            PatentFile.firm_id == current_user.firm_id,
            PatentFile.ip_type == "patent",
            PatentFile.filing_date.is_not(None),
        )
        .all()
    )

    # Batch-load all payments for these files (avoids N+1 per-file queries)
    file_ids = [f.id for f in files if f.filing_date and f.filing_date >= _PRE_2017_CUTOFF]
    all_payments = (
        db.query(AnnuityPayment)
        .filter(AnnuityPayment.file_id.in_(file_ids))
        .all()
        if file_ids else []
    )
    payments_by_file: dict[uuid.UUID, dict[int, AnnuityPayment]] = {}
    for p in all_payments:
        payments_by_file.setdefault(p.file_id, {})[p.annuity_year] = p

    # Batch-load all fees for the annuity year range (avoids N+1 per-year queries)
    fees = _load_fees_batch(db, range(_ANNUNITY_START_YEAR, _ANNUNITY_END_YEAR + 1), today)

    results: list[AnnuityOut] = []
    for file in files:
        # Pre-2017 applications: flag by computing but the spec says
        # "flag but don't compute" -- we skip them here. The frontend
        # can show a warning based on filing_date < cutoff.
        if file.filing_date < _PRE_2017_CUTOFF:
            continue

        payments = payments_by_file.get(file.id, {})

        for year in range(_ANNUNITY_START_YEAR, _ANNUNITY_END_YEAR + 1):
            due_date = _add_years(file.filing_date, year)
            if due_date > window_end and year not in payments:
                # Not in window and not paid -- skip
                continue
            if due_date > window_end and year in payments:
                # Paid but outside window -- include for history
                pass
            fee = fees.get(year)
            results.append(
                _build_annuity_out(file, year, today, fee, payments.get(year))
            )

    results.sort(key=lambda a: a.due_date)
    return results


@router.get("/api/annuities/{file_id}", response_model=list[AnnuityOut])
def list_file_annuities(
    file_id: uuid.UUID,
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
) -> list[AnnuityOut]:
    """Annuity history + upcoming for a single patent."""
    file = (
        db.query(PatentFile)
        .filter(
            PatentFile.id == file_id,
            PatentFile.firm_id == current_user.firm_id,
        )
        .first()
    )
    if file is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "File not found")
    if file.ip_type != "patent":
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Annuities are only available for patents (ip_type='patent')",
        )
    if file.filing_date is None:
        return []

    today = datetime.now(UTC).date()
    payments = {
        p.annuity_year: p
        for p in db.query(AnnuityPayment)
        .filter(AnnuityPayment.file_id == file.id)
        .all()
    }

    # Batch-load fees for all annuity years (avoids 18 per-year queries)
    fees = _load_fees_batch(db, range(_ANNUNITY_START_YEAR, _ANNUNITY_END_YEAR + 1), today)

    results: list[AnnuityOut] = []
    if file.filing_date >= _PRE_2017_CUTOFF:
        for year in range(_ANNUNITY_START_YEAR, _ANNUNITY_END_YEAR + 1):
            fee = fees.get(year)
            results.append(
                _build_annuity_out(file, year, today, fee, payments.get(year))
            )
    results.sort(key=lambda a: a.due_date)
    return results


@router.post(
    "/api/annuities/{file_id}/{annuity_year}/pay",
    response_model=AnnuityPaymentOut,
    status_code=status.HTTP_200_OK,
)
def record_annuity_payment(
    file_id: uuid.UUID,
    annuity_year: int,
    body: AnnuityPay,
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
) -> AnnuityPayment:
    """Record that an annuity was paid. Creates or updates the
    annuity_payments row. Records an `annuity.pay` audit event."""
    if annuity_year < _ANNUNITY_START_YEAR or annuity_year > _ANNUNITY_END_YEAR:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            f"Annuity year must be between {_ANNUNITY_START_YEAR} and {_ANNUNITY_END_YEAR}",
        )

    file = (
        db.query(PatentFile)
        .filter(
            PatentFile.id == file_id,
            PatentFile.firm_id == current_user.firm_id,
        )
        .first()
    )
    if file is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "File not found")
    if file.ip_type != "patent":
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Annuities are only available for patents",
        )
    if file.filing_date is None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "Cannot record annuity for a patent with no filing date",
        )

    due_date = _add_years(file.filing_date, annuity_year)

    payment = (
        db.query(AnnuityPayment)
        .filter(
            AnnuityPayment.file_id == file_id,
            AnnuityPayment.annuity_year == annuity_year,
        )
        .first()
    )

    audit_meta: dict[str, Any] = {
        "annuity_year": annuity_year,
        "paid_date": body.paid_date.isoformat(),
        "paid_amount": body.paid_amount,
        "is_grace_period": body.is_grace_period,
    }

    if payment:
        payment.paid_date = body.paid_date
        payment.paid_amount = body.paid_amount
        payment.is_grace_period = body.is_grace_period
        payment.status = "paid"
        audit_meta["action"] = "update"
    else:
        payment = AnnuityPayment(
            firm_id=current_user.firm_id,
            file_id=file_id,
            annuity_year=annuity_year,
            due_date=due_date,
            paid_date=body.paid_date,
            paid_amount=body.paid_amount,
            is_grace_period=body.is_grace_period,
            status="paid",
        )
        db.add(payment)
        audit_meta["action"] = "create"

    db.flush()
    record_audit(
        db,
        firm_id=current_user.firm_id,
        actor=current_user,
        action="annuity.pay",
        target_type="annuity_payment",
        target_id=payment.id,
        metadata=audit_meta,
    )
    db.commit()
    return payment
