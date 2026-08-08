"""ETEBS tebliğ integration endpoints (spec 019 + spec 025).

Staff-only endpoints for:
- Pasting the per-firm ETEBS token (spec 025)
- Checking connection status with expiry countdown (spec 025)
- Triggering a manual pull of daily tebliğ (spec 019)
- Viewing the tebliğ inbox with triage context (spec 025)

The actual pull logic runs as Procrastinate tasks
(`fetch_and_persist_etebs` → `process_etebs_downloads`, the ADR-0012
two-phase pipeline) — these routes just enqueue Phase 1 and report
status.
"""

from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.settings import settings
from app.models import AuditEvent, Document, Firm, PatentFile
from app.security import CurrentUser, require_staff

router = APIRouter(tags=["etebs"])

# ETEBS tokens are valid for 24 hours (spec 019/025).
_TOKEN_TTL = timedelta(hours=24)


# --- Schemas (spec 025) ---


class ETEBSTokenIn(BaseModel):
    token: str  # the 24h GUID from the ETEBS UI


class ETEBSTokenAck(BaseModel):
    set_at: datetime
    expires_at: datetime  # set_at + 24h


class ETEBSPullSummary(BaseModel):
    ingested: int
    skipped: int
    failed: int


class ETEBSStatusOut(BaseModel):
    connected: bool  # token set and not past 24h
    token_set_at: datetime | None
    expires_at: datetime | None  # token_set_at + 24h, None if no token
    last_pull_at: datetime | None
    last_pull_summary: ETEBSPullSummary | None


class ETEBSPullResponse(BaseModel):
    status: str
    message: str


class ETEBSInboxRow(BaseModel):
    document_id: UUID
    evrak_no: str
    dosya_no: str
    dosya_turu: str
    belge_aciklamasi: str
    teblig_tarihi: str | None
    file_id: UUID | None  # matched matter, None = unmatched
    application_no: str | None
    applicant: str | None
    processed_status: str
    action_hint: str | None
    deadline_date: str | None
    review_state: str  # "needs_review" | "ready" | "urgent"


# --- Endpoints ---


@router.post("/etebs/token", response_model=ETEBSTokenAck)
def set_etebs_token(
    body: ETEBSTokenIn,
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
):
    """Set the firm's ETEBS token. The operator pastes today's 24h
    token from the ETEBS UI. Does not validate against TÜRKPATENT —
    validation happens on the first pull. Never returns the token value.
    """
    now = datetime.now(UTC)
    firm = db.get_one(Firm, current_user.firm_id)
    firm.etebs_token = body.token.strip()
    firm.etebs_token_set_at = now
    db.commit()

    return ETEBSTokenAck(
        set_at=now,
        expires_at=now + _TOKEN_TTL,
    )


@router.get("/etebs/status", response_model=ETEBSStatusOut)
def get_etebs_status(
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
):
    """Returns the firm's ETEBS connection status with expiry countdown
    and last pull summary (from the latest etebs.pull audit event)."""
    firm = db.get_one(Firm, current_user.firm_id)

    token_set_at = firm.etebs_token_set_at
    expires_at = token_set_at + _TOKEN_TTL if token_set_at else None
    now = datetime.now(UTC)
    connected = token_set_at is not None and expires_at is not None and now < expires_at

    # Read last pull summary from the latest etebs.pull audit event.
    last_pull = (
        db.query(AuditEvent)
        .filter(
            AuditEvent.firm_id == current_user.firm_id,
            AuditEvent.action == "etebs.pull",
        )
        .order_by(desc(AuditEvent.created_at))
        .first()
    )

    last_pull_at = last_pull.created_at if last_pull else None
    last_pull_summary = None
    if last_pull and last_pull.payload:
        p = last_pull.payload
        last_pull_summary = ETEBSPullSummary(
            ingested=p.get("ingested", 0),
            skipped=p.get("skipped", 0),
            failed=p.get("failed", 0),
        )

    return ETEBSStatusOut(
        connected=connected,
        token_set_at=token_set_at,
        expires_at=expires_at,
        last_pull_at=last_pull_at,
        last_pull_summary=last_pull_summary,
    )


@router.post(
    "/etebs/pull",
    response_model=ETEBSPullResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def trigger_etebs_pull(
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
):
    """Enqueue the ETEBS tebliğ pull task for the caller's firm.

    Returns 202 immediately — the actual pull runs asynchronously in
    a Procrastinate worker. Returns 400 if no token is set (neither the
    firm column nor the env var fallback).
    """
    firm = db.get_one(Firm, current_user.firm_id)
    token = firm.etebs_token or settings.etebs_token
    if not token:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="ETEBS token yapılandırılmamış. ETEBS arayüzünden token alıp 'Bağlan' diyerek girin.",
        )

    # ADR-0012: Phase 1 (fetch+persist, at-most-once per evrak) defers
    # Phase 2 (process from storage, retryable) itself when done.
    from app.tasks import fetch_and_persist_etebs

    fetch_and_persist_etebs.configure(
        queue="ocr_high",
        lock=f"etebs_pull_{current_user.firm_id}",
    ).defer(
        firm_id=str(current_user.firm_id),
    )

    return ETEBSPullResponse(
        status="accepted",
        message="ETEBS tebliğ çekme işlemi kuyruğa alındı. Tamamlandığında belgeler kutusunda görünecek.",
    )


@router.get("/etebs/inbox", response_model=list[ETEBSInboxRow])
def get_etebs_inbox(
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
):
    """The tebliğ inbox — one row per ingested tebliğ, joined to its
    matter. RLS scopes this to the caller's firm automatically.

    `review_state` is derived:
    - `urgent` if a linked deadline is overdue or due ≤ 7 days
    - `needs_review` if `processed_status` is pending or no action_hint
    - `ready` otherwise
    """
    # Query tebliğ documents joined to their matters. RLS scopes by firm.
    rows = (
        db.query(Document, PatentFile)
        .outerjoin(PatentFile, Document.file_id == PatentFile.id)
        .filter(Document.document_type == "tebligat")
        .order_by(desc(Document.upload_date))
        .all()
    )

    # Query deadlines for review_state derivation.
    from app.models import Deadline

    today = datetime.now(UTC).date()
    deadline_map: dict[UUID, list] = {}
    if rows:
        file_ids = [f.id for _, f in rows if f is not None]
        if file_ids:
            deadlines = (
                db.query(Deadline)
                .filter(
                    Deadline.file_id.in_(file_ids),
                    Deadline.status == "pending",
                )
                .all()
            )
            for d in deadlines:
                deadline_map.setdefault(d.file_id, []).append(d.due_date)

    result = []
    for doc, file in rows:
        data = doc.extracted_data or {}
        evrak_no = data.get("evrak_no", "")
        dosya_no = data.get("dosya_no", "")
        dosya_turu = data.get("dosya_turu", "")
        belge_aciklamasi = data.get("belge_aciklamasi", "")
        teblig_tarihi = data.get("teblig_tarihi")
        action_hint = data.get("action_hint")

        file_id = file.id if file else None
        application_no = file.application_no if file else None
        applicant = file.applicant if file else None

        # Derive review_state.
        deadline_date = None
        review_state = "needs_review"

        if file_id and file_id in deadline_map:
            dates = deadline_map[file_id]
            nearest = min(dates, key=lambda d: abs((d - today).days))
            deadline_date = nearest.isoformat()
            days_until = (nearest - today).days
            if days_until <= 7:
                review_state = "urgent"
            elif doc.processed_status != "pending" and action_hint:
                review_state = "ready"
        elif doc.processed_status != "pending" and action_hint:
            review_state = "ready"

        if doc.processed_status == "pending" or not action_hint:
            if review_state != "urgent":
                review_state = "needs_review"

        result.append(
            ETEBSInboxRow(
                document_id=doc.id,
                evrak_no=evrak_no,
                dosya_no=dosya_no,
                dosya_turu=dosya_turu,
                belge_aciklamasi=belge_aciklamasi,
                teblig_tarihi=teblig_tarihi,
                file_id=file_id,
                application_no=application_no,
                applicant=applicant,
                processed_status=doc.processed_status,
                action_hint=action_hint,
                deadline_date=deadline_date,
                review_state=review_state,
            )
        )

    return result
