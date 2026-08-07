"""Audit log read route (spec 014).

`GET /audit` returns the caller's firm's audit events, newest first. No
`firm_id` filter in the query -- RLS supplies it (ADR-0004), and the
staff-only clause in the policy means a client session sees zero rows even
before `require_staff` returns 403. The `users` join for `actor_email` is a
LEFT JOIN: a system action (extraction) has `actor_user_id IS NULL` and
would drop out of an inner join.
"""

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import AuditEvent, User
from app.schemas import AuditEventOut
from app.security import CurrentUser, require_staff

router = APIRouter(tags=["audit"])


@router.get("/audit", response_model=list[AuditEventOut])
def list_audit(
    target_type: str | None = None,
    action: str | None = None,
    target_id: uuid.UUID | None = None,
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
):
    query = (
        db.query(
            AuditEvent.id,
            AuditEvent.actor_user_id,
            User.email.label("actor_email"),
            AuditEvent.action,
            AuditEvent.target_type,
            AuditEvent.target_id,
            AuditEvent.payload.label("metadata"),
            AuditEvent.created_at,
        )
        .outerjoin(User, AuditEvent.actor_user_id == User.id)
    )

    if target_type:
        query = query.filter(AuditEvent.target_type == target_type)
    if action:
        query = query.filter(AuditEvent.action == action)
    if target_id:
        query = query.filter(AuditEvent.target_id == target_id)

    rows = query.order_by(AuditEvent.created_at.desc()).all()
    return [AuditEventOut.model_validate(row._mapping) for row in rows]
