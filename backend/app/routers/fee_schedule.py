"""Fee schedule router (spec 030).

CRUD for the global fee_schedule_entries table. Staff can list the
active schedule and add new entries (which closes the previous active
entry for the same fee_code). This is global reference data, not
tenant-scoped -- no RLS.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.audit import record_audit
from app.core.database import get_db
from app.models import FeeScheduleEntry
from app.schemas import FeeScheduleEntryCreate, FeeScheduleEntryOut
from app.security import CurrentUser, require_staff

router = APIRouter(tags=["fee-schedule"])


@router.get("/api/fee-schedule", response_model=list[FeeScheduleEntryOut])
def list_fee_schedule(
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
) -> list[FeeScheduleEntryOut]:
    """List the currently active fee schedule entries (effective_to IS NULL
    or effective_to >= today)."""
    today = datetime.now(UTC).date()
    entries = (
        db.query(FeeScheduleEntry)
        .filter(
            (FeeScheduleEntry.effective_to.is_(None))
            | (FeeScheduleEntry.effective_to >= today)
        )
        .order_by(FeeScheduleEntry.fee_code)
        .all()
    )
    return entries


@router.post("/api/fee-schedule", response_model=FeeScheduleEntryOut, status_code=status.HTTP_201_CREATED)
def create_fee_schedule_entry(
    body: FeeScheduleEntryCreate,
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
) -> FeeScheduleEntry:
    """Add a new fee schedule entry. If an entry with the same fee_code
    is currently active, it is closed (effective_to = body.effective_from
    - 1 day) before the new one takes effect."""
    # Close the previous active entry for this fee_code, if any
    prev = (
        db.query(FeeScheduleEntry)
        .filter(
            FeeScheduleEntry.fee_code == body.fee_code,
            (FeeScheduleEntry.effective_to.is_(None))
            | (FeeScheduleEntry.effective_to >= body.effective_from),
        )
        .first()
    )
    if prev:
        prev.effective_to = body.effective_from - timedelta(days=1)

    entry = FeeScheduleEntry(
        fee_code=body.fee_code,
        description_tr=body.description_tr,
        annuity_year=body.annuity_year,
        base_amount=body.base_amount,
        vat_amount=body.vat_amount,
        statutory_charge=body.statutory_charge,
        total_amount=body.total_amount,
        currency="TRY",
        effective_from=body.effective_from,
        effective_to=None,
        source_description=body.source_description,
    )
    db.add(entry)
    db.flush()
    record_audit(
        db,
        firm_id=current_user.firm_id,
        actor=current_user,
        action="fee_schedule.update",
        target_type="fee_schedule_entry",
        target_id=entry.id,
        metadata={
            "fee_code": body.fee_code,
            "effective_from": body.effective_from.isoformat(),
            "total_amount": body.total_amount,
            "closed_previous": str(prev.id) if prev else None,
        },
    )
    db.commit()
    return entry
