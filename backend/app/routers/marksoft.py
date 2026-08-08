"""Marksoft local connector endpoints (ADR-0010 / spec 026).

Two auth modes:
- **API key** (X-Firm-API-Key header): used by the connector agent for
  POST /api/marksoft/sync. The VPS resolves the firm from the key and sets
  app.firm_id for RLS.
- **JWT** (Bearer token): used by firm staff for key management endpoints
  (POST /api/marksoft/key, DELETE /api/marksoft/key, GET /api/marksoft/matters).
"""

from __future__ import annotations

import secrets
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import Firm, MarksoftMatter
from app.security import CurrentUser, require_staff

router = APIRouter(tags=["marksoft"])

_STALE_THRESHOLD_HOURS = 24


# --- Schemas ---


class MarksoftMatterIn(BaseModel):
    application_no: str
    title: str | None = None
    applicant: str | None = None
    ip_type: str | None = None
    status: str | None = None
    raw_data: dict = {}


class MarksoftSyncIn(BaseModel):
    matters: list[MarksoftMatterIn]


class MarksoftSyncAck(BaseModel):
    synced: int
    pruned: int


class MarksoftApiKeyAck(BaseModel):
    api_key: str


class MarksoftMatterOut(BaseModel):
    application_no: str
    title: str | None
    applicant: str | None
    ip_type: str | None
    status: str | None
    last_seen_at: datetime


# --- API key auth ---


def _resolve_firm_by_api_key(
    db: Session, api_key: str
) -> Firm:
    """Resolve a firm by its Marksoft API key and set app.firm_id for RLS."""
    firm = (
        db.query(Firm)
        .filter(Firm.marksoft_api_key == api_key)
        .first()
    )
    if firm is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing API key",
        )
    db.execute(
        text("SELECT set_config('app.firm_id', :fid, true)"),
        {"fid": str(firm.id)},
    )
    return firm


# --- Endpoints ---


@router.post("/api/marksoft/sync", response_model=MarksoftSyncAck)
def sync_marksoft_matters(
    body: MarksoftSyncIn,
    x_firm_api_key: str | None = Header(default=None, alias="X-Firm-API-Key"),
    db: Session = Depends(get_db),
):
    """Receive matter data from the Marksoft local connector agent.

    Auth: X-Firm-API-Key header (per-firm API key, not JWT). The VPS
    resolves the firm from the key and sets app.firm_id for RLS.

    Upserts each matter into marksoft_matters. Prunes matters not seen
    in this sync (last_seen_at older than 24h).
    """
    if not x_firm_api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing X-Firm-API-Key header",
        )
    firm = _resolve_firm_by_api_key(db, x_firm_api_key)

    now = datetime.now(UTC)
    synced = 0

    for matter in body.matters:
        existing = (
            db.query(MarksoftMatter)
            .filter_by(firm_id=firm.id, application_no=matter.application_no)
            .first()
        )
        if existing:
            existing.title = matter.title
            existing.applicant = matter.applicant
            existing.ip_type = matter.ip_type
            existing.status = matter.status
            existing.raw_data = matter.raw_data
            existing.last_seen_at = now
        else:
            db.add(
                MarksoftMatter(
                    firm_id=firm.id,
                    application_no=matter.application_no,
                    title=matter.title,
                    applicant=matter.applicant,
                    ip_type=matter.ip_type,
                    status=matter.status,
                    raw_data=matter.raw_data,
                    last_seen_at=now,
                )
            )
        synced += 1

    # Prune matters not seen in the last 24h (connector stopped or matter
    # deleted from Marksoft).
    cutoff = now - timedelta(hours=_STALE_THRESHOLD_HOURS)
    stale = (
        db.query(MarksoftMatter)
        .filter(
            MarksoftMatter.firm_id == firm.id,
            MarksoftMatter.last_seen_at < cutoff,
        )
        .all()
    )
    pruned = len(stale)
    for s in stale:
        db.delete(s)

    db.commit()
    return MarksoftSyncAck(synced=synced, pruned=pruned)


@router.post("/api/marksoft/key", response_model=MarksoftApiKeyAck)
def issue_marksoft_api_key(
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
):
    """Issue a new Marksoft API key for the firm. Replaces any existing key."""
    firm = db.get_one(Firm, current_user.firm_id)
    api_key = secrets.token_urlsafe(32)
    firm.marksoft_api_key = api_key
    db.commit()
    return MarksoftApiKeyAck(api_key=api_key)


@router.delete("/api/marksoft/key", status_code=status.HTTP_204_NO_CONTENT)
def revoke_marksoft_api_key(
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
):
    """Revoke the firm's Marksoft API key."""
    firm = db.get_one(Firm, current_user.firm_id)
    firm.marksoft_api_key = None
    db.commit()


@router.get("/api/marksoft/matters", response_model=list[MarksoftMatterOut])
def list_marksoft_matters(
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
):
    """List the firm's cached Marksoft matters."""
    rows = (
        db.query(MarksoftMatter)
        .filter_by(firm_id=current_user.firm_id)
        .order_by(MarksoftMatter.application_no)
        .all()
    )
    return [
        MarksoftMatterOut(
            application_no=r.application_no,
            title=r.title,
            applicant=r.applicant,
            ip_type=r.ip_type,
            status=r.status,
            last_seen_at=r.last_seen_at,
        )
        for r in rows
    ]
