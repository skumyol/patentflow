"""Audit log write helper (spec 014).

One function, called from each logged route, that appends a row to
`audit_events` inside the caller's existing transaction. The point of
sharing the transaction: a route that fails (4xx/5xx) is rolled back by
`get_db`, which drops the audit row too -- an event that did not happen is
not logged. The helper therefore does not flush or commit on its own; the
caller's `db.flush()`/commit boundary covers it.
"""

import uuid

from sqlalchemy.orm import Session

from app.models import AuditEvent
from app.security import CurrentUser


def record_audit(
    db: Session,
    *,
    firm_id: uuid.UUID,
    actor: CurrentUser | None,
    action: str,
    target_type: str,
    target_id: uuid.UUID | None,
    metadata: dict | None = None,
) -> None:
    """Append one audit_events row in the caller's firm context.

    `actor` is None for system actions (the extraction task); the row's
    `actor_user_id` is then NULL. `firm_id` is taken explicitly rather than
    derived from `actor` so the background-task call site (which has no
    CurrentUser, only a firm_id string) is uniform with the route call sites.
    """
    db.add(
        AuditEvent(
            firm_id=firm_id,
            actor_user_id=actor.id if actor is not None else None,
            action=action,
            target_type=target_type,
            target_id=target_id,
            payload=metadata or {},
        )
    )
