"""Reports dashboard: firm-wide operational metrics (spec 018).

One read-only endpoint, staff-only. Every query goes through the RLS-scoped
session — `get_current_user` sets `app.firm_id` before the route runs, so
no `firm_id` filter is needed in any query (ADR-0004). No new tables; this
reads `patent_files`, `deadlines`, and `ai_drafts` through the same session
every other route uses.
"""

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import AIDraft, Deadline, PatentFile
from app.schemas import ReportSummary
from app.security import CurrentUser, require_staff

router = APIRouter(tags=["reports"])


@router.get("/reports", response_model=ReportSummary)
def get_reports(
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
):
    today = datetime.now(UTC).date()
    thirty_days = today + timedelta(days=30)

    # Matters by status — GROUP BY patent_files.status.
    status_rows = (
        db.query(PatentFile.status, func.count(PatentFile.id))
        .group_by(PatentFile.status)
        .all()
    )
    matters_by_status = {status: count for status, count in status_rows}

    # Overdue: due_date < today AND status = 'pending' (open).
    # A cancelled/completed deadline is not overdue — it's settled.
    overdue = (
        db.query(func.count(Deadline.id))
        .filter(Deadline.due_date < today, Deadline.status == "pending")
        .scalar()
    )

    # Due within 30 days: due_date <= today+30 AND status = 'pending'.
    # Includes today (a deadline due today is urgent, not excluded).
    due_soon = (
        db.query(func.count(Deadline.id))
        .filter(
            Deadline.due_date <= thirty_days,
            Deadline.due_date >= today,
            Deadline.status == "pending",
        )
        .scalar()
    )

    # AI drafts by state — GROUP BY ai_drafts.status.
    draft_rows = (
        db.query(AIDraft.status, func.count(AIDraft.id))
        .group_by(AIDraft.status)
        .all()
    )
    ai_drafts_by_state = {state: count for state, count in draft_rows}

    # Accepted-after-review share: approved / total. 0.0 if no drafts —
    # a divide-by-zero would crash the endpoint on a fresh firm.
    total_drafts = sum(ai_drafts_by_state.values())
    approved = ai_drafts_by_state.get("approved", 0)
    accepted_share = approved / total_drafts if total_drafts > 0 else 0.0

    return ReportSummary(
        matters_by_status=matters_by_status,
        overdue_deadlines=overdue or 0,
        deadlines_due_within_30_days=due_soon or 0,
        ai_drafts_by_state=ai_drafts_by_state,
        ai_drafts_accepted_share=accepted_share,
    )
