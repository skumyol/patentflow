"""Cross-file deadline listing (spec 009).

`GET /files/{id}` already returns one file's deadlines. This answers the
question that actually matters day to day -- "what is due across the whole
firm?" -- which previously required opening every file in turn.
"""

from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import Deadline, PatentFile
from app.schemas import DeadlineWithFileOut
from app.security import CurrentUser, get_current_user

router = APIRouter(tags=["deadlines"])


@router.get("/deadlines", response_model=list[DeadlineWithFileOut])
def list_deadlines(
    status: str | None = None,
    due_before: date | None = None,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Every deadline in the caller's firm, soonest first, joined to its file
    so a list row needs no follow-up request.

    No `firm_id` filter here on purpose: the RLS policies on both `deadlines`
    and `patent_files` supply it, and adding an app-level one would hide
    whether RLS is actually doing its job (ADR-0004). The join is inner, so a
    deadline whose file is invisible to this tenant drops out rather than
    rendering with a blank application number.
    """
    query = (
        db.query(
            Deadline.id,
            Deadline.file_id,
            Deadline.deadline_type,
            Deadline.due_date,
            Deadline.description,
            Deadline.status,
            PatentFile.application_no,
            PatentFile.title.label("file_title"),
        )
        .join(PatentFile, Deadline.file_id == PatentFile.id)
    )

    if status:
        query = query.filter(Deadline.status == status)
    if due_before:
        query = query.filter(Deadline.due_date <= due_before)

    rows = query.order_by(Deadline.due_date.asc()).all()
    return [DeadlineWithFileOut.model_validate(row._mapping) for row in rows]
