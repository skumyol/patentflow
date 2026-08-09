"""Cross-file deadline listing (spec 009) + manual create/edit (spec 013)
+ .ics calendar export (spec 017) + urgency summary (spec 022)
+ review queue and rule-derived override (spec 023).

`GET /files/{id}` already returns one file's deadlines. `GET /deadlines`
answers the question that actually matters day to day -- "what is due across
the whole firm?" -- which previously required opening every file in turn.
The POST/PATCH routes let staff track deadlines that never appear in an
official letter (renewals, hearing dates, reminders) instead of keeping them
on a sticky note outside the system.
"""

import uuid
from datetime import UTC, date, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.audit import record_audit
from app.core.database import get_db
from app.deadlines import get_rule_for_firm
from app.ics import generate_ics
from app.models import Deadline, PatentFile
from app.schemas import (
    DeadlineApprove,
    DeadlineCreate,
    DeadlineOut,
    DeadlineReviewOut,
    DeadlineUpdate,
    DeadlineUrgencyOut,
    DeadlineWithFileOut,
)
from app.security import CurrentUser, get_current_user, require_staff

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


@router.post(
    "/files/{file_id}/deadlines",
    response_model=DeadlineOut,
    status_code=status.HTTP_201_CREATED,
)
def create_deadline(
    file_id: uuid.UUID,
    body: DeadlineCreate,
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
):
    """Staff create a deadline by hand on a file (spec 013).

    `firm_id` comes from the caller, never the body -- the row belongs to the
    caller's firm, and the file is RLS-scoped so a foreign firm's `file_id`
    is a 404 here rather than a cross-tenant write. Clients are blocked by
    `require_staff` before any query.
    """
    if db.get(PatentFile, file_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dosya bulunamadı.")

    deadline = Deadline(
        firm_id=current_user.firm_id,
        file_id=file_id,
        deadline_type=body.deadline_type,
        due_date=body.due_date,
        description=body.description,
        status=body.status,
    )
    db.add(deadline)
    db.flush()
    record_audit(
        db,
        firm_id=current_user.firm_id,
        actor=current_user,
        action="deadline.create",
        target_type="deadline",
        target_id=deadline.id,
        metadata={"file_id": str(file_id), "deadline_type": body.deadline_type},
    )
    return deadline


@router.patch("/deadlines/{deadline_id}", response_model=DeadlineOut)
def update_deadline(
    deadline_id: uuid.UUID,
    body: DeadlineUpdate,
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
):
    """Staff edit a deadline: type, due date, description, or status (spec 013).

    `file_id` and `firm_id` are not editable -- there is no body field for
    either, so a deadline cannot be moved to another file. Only supplied
    fields are written (`exclude_unset`), the same pattern as
    `PATCH /files/{id}`; an empty body is a no-op returning the unchanged row.

    Spec 023 / ADR-005 point 4: when ``due_date`` is changed on a rule-derived
    deadline (``rule_id`` is not null), a ``reason`` is required. The previous
    ``due_date`` is saved to ``previous_due_date`` and the audit action is
    ``deadline.override`` instead of ``deadline.update``. Manual deadlines
    (``rule_id = NULL``) are unaffected.
    """
    deadline = db.get(Deadline, deadline_id)
    if deadline is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Süre bulunamadı.")

    updates = body.model_dump(exclude_unset=True)
    is_overriding_due_date = "due_date" in updates and updates["due_date"] != deadline.due_date
    is_rule_derived = deadline.rule_id is not None

    # ADR-005 point 4: overriding a rule-derived date requires a written reason.
    if is_overriding_due_date and is_rule_derived:
        if not updates.get("reason"):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Kuraldan türetilen sürenin tarihinin değiştirilmesi için bir gerekçe gereklidir.",
            )
        # Save the previous date before overwriting.
        deadline.previous_due_date = deadline.due_date

    # `reason` is not a column on Deadline — it's metadata for the audit event.
    reason = updates.pop("reason", None)

    for field, value in updates.items():
        setattr(deadline, field, value)
    db.flush()

    if is_overriding_due_date and is_rule_derived:
        audit_metadata = {
            "previous_due_date": str(deadline.previous_due_date) if deadline.previous_due_date else None,
            "new_due_date": str(deadline.due_date),
            "reason": reason,
        }
        record_audit(
            db,
            firm_id=current_user.firm_id,
            actor=current_user,
            action="deadline.override",
            target_type="deadline",
            target_id=deadline.id,
            metadata=audit_metadata,
        )
    else:
        record_audit(
            db,
            firm_id=current_user.firm_id,
            actor=current_user,
            action="deadline.update",
            target_type="deadline",
            target_id=deadline.id,
            metadata={"fields": list(updates.keys())},
        )
    return deadline


# --- .ics calendar export (spec 017) ---


@router.get("/deadlines.ics")
def export_deadlines_ics(
    token: str = Query(..., description="Bearer token — calendar clients cannot set headers"),
    db: Session = Depends(get_db),
):
    """iCalendar feed of all open deadlines in the caller's firm.

    Calendar clients (Google Calendar, Apple Calendar) subscribe to a URL
    but cannot send an Authorization header, so the bearer token is passed
    as a query parameter. The token is the same JWT used everywhere else;
    it is read-only (this endpoint only SELECTs) and revocable by changing
    the user's password (which rotates the JWT secret payload via exp).

    Only `status = 'pending'` deadlines are exported — completed/cancelled
    deadlines are absent from the feed.
    """
    # Validate the token and set RLS context — same logic as
    # get_current_user, but we can't use Depends because the token comes
    # from a query param, not an Authorization header.
    import jwt

    from app.core.settings import settings

    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
        user_uuid = uuid.UUID(payload.get("sub", ""))
        firm_uuid = uuid.UUID(payload.get("firm_id", ""))
    except (jwt.PyJWTError, ValueError, TypeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Geçersiz token.",
        ) from exc

    from sqlalchemy import text as sql_text

    db.execute(sql_text("SELECT set_config('app.firm_id', :fid, true)"), {"fid": str(firm_uuid)})

    # Verify the user is staff — clients don't get a firm-wide feed.
    row = db.execute(
        sql_text("SELECT role FROM users WHERE id = :uid"), {"uid": str(user_uuid)}
    ).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Geçersiz token.",
        )
    if row.role != "staff":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Bu işlem için yetkiniz yok.",
        )

    rows = (
        db.query(
            Deadline.id,
            Deadline.deadline_type,
            Deadline.due_date,
            Deadline.description,
            PatentFile.application_no,
            PatentFile.title.label("file_title"),
        )
        .join(PatentFile, Deadline.file_id == PatentFile.id)
        .filter(Deadline.status == "pending")
        .order_by(Deadline.due_date.asc())
        .all()
    )

    ics_content = generate_ics(
        [
            {
                "id": str(r.id),
                "deadline_type": r.deadline_type,
                "due_date": r.due_date,
                "description": r.description,
                "application_no": r.application_no,
                "file_title": r.file_title,
            }
            for r in rows
        ]
    )

    return Response(
        content=ics_content,
        media_type="text/calendar; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="patentflow-deadlines.ics"',
        },
    )


# --- Deadline urgency summary (spec 022) ---


@router.get("/deadlines/urgency", response_model=DeadlineUrgencyOut)
def get_deadline_urgency(
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
):
    """Urgency counts for nav badge and dashboard alert (spec 022).

    Returns counts of pending deadlines grouped by urgency level:
    - overdue: due_date < today
    - today: due_date == today
    - due_within_7_days: due_date within the next 7 days (excluding today)
    - due_within_30_days: due_date within the next 30 days (excluding 7-day)

    The frontend uses these for the nav badge count and to decide whether
    to show an audible/visual alert. No new tables — this is a COUNT query
    against the existing deadlines table, RLS-scoped.
    """
    today = datetime.now(UTC).date()

    base_query = (
        db.query(func.count(Deadline.id))
        .filter(Deadline.status == "pending")
    )

    overdue = base_query.filter(Deadline.due_date < today).scalar() or 0
    due_today = base_query.filter(Deadline.due_date == today).scalar() or 0
    due_within_7 = (
        base_query.filter(
            Deadline.due_date > today,
            Deadline.due_date <= today.__class__.fromordinal(today.toordinal() + 7),
        ).scalar()
        or 0
    )
    due_within_30 = (
        base_query.filter(
            Deadline.due_date > today.__class__.fromordinal(today.toordinal() + 7),
            Deadline.due_date <= today.__class__.fromordinal(today.toordinal() + 30),
        ).scalar()
        or 0
    )

    return DeadlineUrgencyOut(
        overdue=overdue,
        due_today=due_today,
        due_within_7_days=due_within_7,
        due_within_30_days=due_within_30,
    )


# --- Review queue and approval (spec 023) ---


@router.get("/deadlines/review", response_model=list[DeadlineReviewOut])
def list_review_queue(
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
):
    """Deadlines awaiting human review (spec 023 / ADR-005).

    Returns deadlines with ``status = 'needs_review'``, joined to
    ``patent_files`` for context, soonest ``due_date`` first. Each row
    carries the explainability fields (rule_id, basis_date, offset_days,
    confidence) and the rule's Turkish description looked up from the rule
    library.

    Same RLS-scoped query pattern as ``GET /deadlines`` (spec 009) — no
    ``firm_id`` filter in the query body. Clients are blocked by
    ``require_staff``.
    """
    rows = (
        db.query(
            Deadline.id,
            Deadline.file_id,
            Deadline.deadline_type,
            Deadline.due_date,
            Deadline.description,
            Deadline.status,
            Deadline.rule_id,
            Deadline.basis_date,
            Deadline.offset_days,
            Deadline.confidence,
            PatentFile.application_no,
            PatentFile.title.label("file_title"),
        )
        .join(PatentFile, Deadline.file_id == PatentFile.id)
        .filter(Deadline.status == "needs_review")
        .order_by(Deadline.due_date.asc())
        .all()
    )

    result = []
    for row in rows:
        mapping = row._mapping
        rule = (
            get_rule_for_firm(db, current_user.firm_id, mapping.rule_id)
            if mapping.rule_id
            else None
        )
        result.append(
            DeadlineReviewOut(
                id=mapping.id,
                file_id=mapping.file_id,
                deadline_type=mapping.deadline_type,
                due_date=mapping.due_date,
                description=mapping.description,
                status=mapping.status,
                application_no=mapping.application_no,
                file_title=mapping.file_title,
                rule_id=mapping.rule_id,
                basis_date=mapping.basis_date,
                offset_days=mapping.offset_days,
                confidence=mapping.confidence,
                rule_description_tr=rule.description_tr if rule else None,
            )
        )
    return result


@router.post("/deadlines/{deadline_id}/approve", response_model=DeadlineOut)
def approve_deadline(
    deadline_id: uuid.UUID,
    body: DeadlineApprove,
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
):
    """Approve a reviewed deadline, moving ``needs_review`` → ``pending``
    (spec 023).

    If ``body.due_date`` is provided and differs from the current
    ``due_date``, the current ``due_date`` is saved to
    ``previous_due_date`` before the update. Records a
    ``deadline.approve`` audit event with both dates in metadata.

    Returns 409 if the deadline's status is not ``needs_review`` — approving
    an already-live deadline is a rejected no-op, not a silent success.
    """
    deadline = db.get(Deadline, deadline_id)
    if deadline is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Süre bulunamadı.")

    if deadline.status != "needs_review":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Bu süre zaten onaylanmış veya iptal edilmiş.",
        )

    previous_due_date = None
    new_due_date = deadline.due_date
    if body.due_date is not None and body.due_date != deadline.due_date:
        previous_due_date = deadline.due_date
        deadline.previous_due_date = previous_due_date
        deadline.due_date = body.due_date
        new_due_date = body.due_date

    deadline.status = "pending"
    db.flush()
    record_audit(
        db,
        firm_id=current_user.firm_id,
        actor=current_user,
        action="deadline.approve",
        target_type="deadline",
        target_id=deadline.id,
        metadata={
            "previous_due_date": str(previous_due_date) if previous_due_date else None,
            "new_due_date": str(new_due_date),
        },
    )
    return deadline
