"""EPATS workflow helper router (spec 031).

Preparation/tracking only — PatentFlow does NOT file in EPATS. The
operator completes the action in EPATS manually and records confirmation
here. Checklists are created from templates per action type.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.audit import record_audit
from app.core.database import get_db
from app.models import EpatsChecklist, EpatsChecklistItem, PatentFile
from app.schemas import (
    ChecklistCreate,
    ChecklistFile,
    ChecklistItemOut,
    ChecklistItemToggle,
    ChecklistOut,
)
from app.security import CurrentUser, require_staff

router = APIRouter(tags=["epats-checklists"])

# Static checklist templates per action type. These are reference data,
# not DB-backed — they don't change per firm.
CHECKLIST_TEMPLATES: dict[str, list[str]] = {
    "search_request": [
        "Vekaletname (yetki belgesi)",
        "Araştırma talep dilekçesi",
        "Ücret ödendi (EPATS)",
        "Başvuru numarası doğrulandı",
    ],
    "examination_request": [
        "Vekaletname",
        "İnceleme talep dilekçesi",
        "Araştırma raporu alındı",
        "Ücret ödendi (EPATS)",
    ],
    "annuity_payment": [
        "Yıllık ücret tutarı doğrulandı",
        "Ödeme yapıldı (EPATS)",
        "Dekont alındı",
    ],
    "response_to_oa": [
        "Tebliğ tarihi doğrulandı",
        "Süre hesaplandı (3 ay)",
        "Cevap dilekçesi hazırlandı",
        "İstem değişiklikleri (varsa)",
        "Ücret ödendi (EPATS)",
        "Cevap EPATS'a yüklendi",
    ],
    "divisional": [
        "Ana başvuru numarası",
        "Bölünmüş başvuru dilekçesi",
        "Yeni istemler",
        "Ücret ödendi (EPATS)",
    ],
    "pct_national_phase": [
        "PCT başvuru numarası",
        "Ulusal faz giriş dilekçesi",
        "Türkçe çeviri",
        "Ücret ödendi (EPATS)",
    ],
}


def _checklist_to_out(cl: EpatsChecklist, items: list[EpatsChecklistItem]) -> ChecklistOut:
    return ChecklistOut(
        id=cl.id,
        file_id=cl.file_id,
        action_type=cl.action_type,
        title=cl.title,
        status=cl.status,
        filed_date=cl.filed_date,
        filed_by=cl.filed_by,
        receipt_document_id=cl.receipt_document_id,
        notes=cl.notes,
        items=sorted(items, key=lambda i: i.sort_order),
    )


@router.post("/api/epats-checklists", response_model=ChecklistOut, status_code=status.HTTP_201_CREATED)
def create_checklist(
    body: ChecklistCreate,
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
) -> ChecklistOut:
    """Create a checklist with template items for the given action_type."""
    if body.action_type not in CHECKLIST_TEMPLATES:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            f"Invalid action_type. Must be one of: {', '.join(CHECKLIST_TEMPLATES.keys())}",
        )

    file = (
        db.query(PatentFile)
        .filter(
            PatentFile.id == body.file_id,
            PatentFile.firm_id == current_user.firm_id,
        )
        .first()
    )
    if file is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "File not found")

    cl = EpatsChecklist(
        firm_id=current_user.firm_id,
        file_id=body.file_id,
        action_type=body.action_type,
        title=body.title,
        notes=body.notes,
    )
    db.add(cl)
    db.flush()

    template = CHECKLIST_TEMPLATES[body.action_type]
    items = []
    for i, label in enumerate(template):
        item = EpatsChecklistItem(
            firm_id=current_user.firm_id,
            checklist_id=cl.id,
            label=label,
            sort_order=i,
        )
        db.add(item)
        items.append(item)

    record_audit(
        db,
        firm_id=current_user.firm_id,
        actor=current_user,
        action="epats.checklist.create",
        target_type="epats_checklist",
        target_id=cl.id,
        metadata={"action_type": body.action_type, "file_id": str(body.file_id)},
    )
    db.commit()
    return _checklist_to_out(cl, items)


@router.get("/api/epats-checklists", response_model=list[ChecklistOut])
def list_checklists(
    file_id: uuid.UUID = Query(...),
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
) -> list[ChecklistOut]:
    """List checklists for a file, with items."""
    checklists = (
        db.query(EpatsChecklist)
        .filter(
            EpatsChecklist.file_id == file_id,
            EpatsChecklist.firm_id == current_user.firm_id,
        )
        .order_by(EpatsChecklist.created_at.desc())
        .all()
    )
    if not checklists:
        return []
    all_items = (
        db.query(EpatsChecklistItem)
        .filter(
            EpatsChecklistItem.checklist_id.in_([c.id for c in checklists]),
        )
        .all()
    )
    items_by_cl: dict[uuid.UUID, list[EpatsChecklistItem]] = {}
    for item in all_items:
        items_by_cl.setdefault(item.checklist_id, []).append(item)
    return [_checklist_to_out(cl, items_by_cl.get(cl.id, [])) for cl in checklists]


@router.patch("/api/epats-checklists/{checklist_id}/items/{item_id}")
def toggle_item(
    checklist_id: uuid.UUID,
    item_id: uuid.UUID,
    body: ChecklistItemToggle,
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Check/uncheck a checklist item."""
    item = (
        db.query(EpatsChecklistItem)
        .filter(
            EpatsChecklistItem.id == item_id,
            EpatsChecklistItem.checklist_id == checklist_id,
            EpatsChecklistItem.firm_id == current_user.firm_id,
        )
        .first()
    )
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Checklist item not found")
    item.is_checked = body.is_checked
    item.checked_at = datetime.now(UTC) if body.is_checked else None
    db.commit()
    return {"is_checked": item.is_checked, "checked_at": item.checked_at.isoformat() if item.checked_at else None}


@router.post("/api/epats-checklists/{checklist_id}/file", response_model=ChecklistOut)
def record_filing(
    checklist_id: uuid.UUID,
    body: ChecklistFile,
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
) -> ChecklistOut:
    """Record that the user manually completed the action in EPATS.
    Sets status='filed', filed_date, filed_by. Records an audit event."""
    cl = (
        db.query(EpatsChecklist)
        .filter(
            EpatsChecklist.id == checklist_id,
            EpatsChecklist.firm_id == current_user.firm_id,
        )
        .first()
    )
    if cl is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Checklist not found")
    cl.status = "filed"
    cl.filed_date = body.filed_date
    cl.filed_by = current_user.id
    if body.receipt_document_id:
        cl.receipt_document_id = body.receipt_document_id
    if body.notes:
        cl.notes = body.notes

    items = (
        db.query(EpatsChecklistItem)
        .filter(EpatsChecklistItem.checklist_id == cl.id)
        .all()
    )

    record_audit(
        db,
        firm_id=current_user.firm_id,
        actor=current_user,
        action="epats.checklist.filed",
        target_type="epats_checklist",
        target_id=cl.id,
        metadata={
            "filed_date": body.filed_date.isoformat(),
            "action_type": cl.action_type,
        },
    )
    db.commit()
    return _checklist_to_out(cl, items)


@router.delete("/api/epats-checklists/{checklist_id}", response_model=ChecklistOut)
def cancel_checklist(
    checklist_id: uuid.UUID,
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
) -> ChecklistOut:
    """Cancel a checklist (soft delete — sets status='cancelled')."""
    cl = (
        db.query(EpatsChecklist)
        .filter(
            EpatsChecklist.id == checklist_id,
            EpatsChecklist.firm_id == current_user.firm_id,
        )
        .first()
    )
    if cl is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Checklist not found")
    cl.status = "cancelled"
    items = (
        db.query(EpatsChecklistItem)
        .filter(EpatsChecklistItem.checklist_id == cl.id)
        .all()
    )
    db.commit()
    return _checklist_to_out(cl, items)
