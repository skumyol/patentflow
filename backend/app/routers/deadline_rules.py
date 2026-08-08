"""Configurable deadline rules router (spec 029).

Per-firm deadline rule management. Staff can list, create, edit, and
soft-delete rules. Rules are seeded from the defaults in
app/deadlines.py on first access (GET seeds if the table is empty for
the firm).
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.audit import record_audit
from app.core.database import get_db
from app.deadlines import RULES
from app.models import DeadlineRuleConfig
from app.security import CurrentUser, require_staff

router = APIRouter(tags=["deadline-rules"])

_VALID_BASIS = {"notification_date", "publication_date", "filing_date", "priority_date"}


class DeadlineRuleOut(BaseModel):
    id: uuid.UUID
    rule_id: str
    action_keyword: str
    offset_days: int
    basis: str
    legal_source: str | None
    description_tr: str
    is_active: bool

    model_config = {"from_attributes": True}


class DeadlineRuleCreate(BaseModel):
    rule_id: str = Field(..., min_length=1, max_length=50)
    action_keyword: str = Field(..., min_length=1)
    offset_days: int = Field(..., ge=1)
    basis: str
    legal_source: str | None = None
    description_tr: str = Field(..., min_length=1)


class DeadlineRuleUpdate(BaseModel):
    action_keyword: str | None = None
    offset_days: int | None = Field(None, ge=1)
    basis: str | None = None
    legal_source: str | None = None
    description_tr: str | None = None
    is_active: bool | None = None


def _seed_defaults(db: Session, firm_id: uuid.UUID) -> None:
    """Seed the 5 default rules for a firm if none exist yet.

    Does NOT commit — the caller's get_db dependency commits at the end
    of the request. Committing here would end the transaction and lose
    the transaction-local app.firm_id setting (RLS).
    """
    existing = db.query(DeadlineRuleConfig).filter_by(firm_id=firm_id).count()
    if existing > 0:
        return
    for rule in RULES:
        db.add(
            DeadlineRuleConfig(
                id=uuid.uuid4(),
                firm_id=firm_id,
                rule_id=rule.rule_id,
                action_keyword=rule.action_keyword,
                offset_days=rule.offset_days,
                basis=rule.basis,
                legal_source=rule.legal_source,
                description_tr=rule.description_tr,
                is_active=True,
            )
        )
    db.flush()


@router.get("/api/deadline-rules", response_model=list[DeadlineRuleOut])
def list_deadline_rules(
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
):
    """List the firm's deadline rules. Seeds defaults on first access."""
    _seed_defaults(db, current_user.firm_id)
    rules = (
        db.query(DeadlineRuleConfig)
        .filter_by(firm_id=current_user.firm_id)
        .order_by(DeadlineRuleConfig.created_at)
        .all()
    )
    return rules


@router.post(
    "/api/deadline-rules",
    response_model=DeadlineRuleOut,
    status_code=status.HTTP_201_CREATED,
)
def create_deadline_rule(
    body: DeadlineRuleCreate,
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
):
    """Create a new deadline rule for the firm."""
    if body.basis not in _VALID_BASIS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Geçersiz basis değeri. İzin verilenler: {', '.join(sorted(_VALID_BASIS))}",
        )

    existing = (
        db.query(DeadlineRuleConfig)
        .filter_by(firm_id=current_user.firm_id, rule_id=body.rule_id)
        .first()
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"'{body.rule_id}' kural kimliği zaten mevcut.",
        )

    rule = DeadlineRuleConfig(
        id=uuid.uuid4(),
        firm_id=current_user.firm_id,
        rule_id=body.rule_id,
        action_keyword=body.action_keyword,
        offset_days=body.offset_days,
        basis=body.basis,
        legal_source=body.legal_source,
        description_tr=body.description_tr,
        is_active=True,
    )
    db.add(rule)
    db.flush()
    record_audit(
        db,
        firm_id=current_user.firm_id,
        actor=current_user,
        action="deadline_rule.create",
        target_type="deadline_rule_config",
        target_id=rule.id,
        metadata={"rule_id": body.rule_id},
    )
    db.commit()
    return rule


@router.patch("/api/deadline-rules/{rule_db_id}", response_model=DeadlineRuleOut)
def update_deadline_rule(
    rule_db_id: uuid.UUID,
    body: DeadlineRuleUpdate,
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
):
    """Update a deadline rule. Only provided fields are written."""
    rule = db.get(DeadlineRuleConfig, rule_db_id)
    if rule is None or rule.firm_id != current_user.firm_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Kural bulunamadı.")

    updates = body.model_dump(exclude_unset=True)

    if "basis" in updates and updates["basis"] not in _VALID_BASIS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Geçersiz basis değeri. İzin verilenler: {', '.join(sorted(_VALID_BASIS))}",
        )

    for field, value in updates.items():
        setattr(rule, field, value)
    db.flush()
    record_audit(
        db,
        firm_id=current_user.firm_id,
        actor=current_user,
        action="deadline_rule.update",
        target_type="deadline_rule_config",
        target_id=rule.id,
        metadata={"fields": list(updates.keys()), "rule_id": rule.rule_id},
    )
    db.commit()
    return rule


@router.delete("/api/deadline-rules/{rule_db_id}", response_model=DeadlineRuleOut)
def delete_deadline_rule(
    rule_db_id: uuid.UUID,
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
):
    """Soft-delete a deadline rule (sets is_active=false)."""
    rule = db.get(DeadlineRuleConfig, rule_db_id)
    if rule is None or rule.firm_id != current_user.firm_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Kural bulunamadı.")

    rule.is_active = False
    db.flush()
    record_audit(
        db,
        firm_id=current_user.firm_id,
        actor=current_user,
        action="deadline_rule.delete",
        target_type="deadline_rule_config",
        target_id=rule.id,
        metadata={"rule_id": rule.rule_id},
    )
    db.commit()
    return rule
