"""Claim comparison assistant router (spec 035).

Staff-only endpoints for LLM-based element-by-element comparison of
patent claims against prior-art documents. Comparisons run
asynchronously via procrastinate — POST returns 201 with status='pending',
and the frontend polls GET until status='completed' or 'failed'.
"""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.audit import record_audit
from app.core.database import get_db
from app.core.settings import settings
from app.models import ClaimComparison, ClaimComparisonElement, Document, PatentFile
from app.schemas import (
    ClaimComparisonCreate,
    ClaimComparisonElementNotesUpdate,
    ClaimComparisonElementOut,
    ClaimComparisonOut,
    ClaimComparisonSummary,
)
from app.security import CurrentUser, require_staff
from app.tasks import run_claim_comparison

router = APIRouter(tags=["claim-comparison"])


def _comparison_to_out(
    comparison: ClaimComparison,
    elements: list[ClaimComparisonElement],
) -> ClaimComparisonOut:
    return ClaimComparisonOut(
        id=comparison.id,
        file_id=comparison.file_id,
        claim_text=comparison.claim_text,
        claim_label=comparison.claim_label,
        prior_art_document_id=comparison.prior_art_document_id,
        status=comparison.status,
        error_message=comparison.error_message,
        model_used=comparison.model_used,
        created_by=comparison.created_by,
        created_at=comparison.created_at,
        completed_at=comparison.completed_at,
        elements=sorted(
            [ClaimComparisonElementOut.model_validate(e) for e in elements],
            key=lambda e: e.sort_order,
        ),
    )


@router.post(
    "/api/files/{file_id}/claim-comparisons",
    response_model=ClaimComparisonOut,
    status_code=status.HTTP_201_CREATED,
)
def create_comparison(
    file_id: uuid.UUID,
    body: ClaimComparisonCreate,
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
) -> ClaimComparisonOut:
    """Create a claim comparison. Returns 201 with status='pending'."""
    if len(body.claim_text.strip()) < 50:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "claim_text must be at least 50 characters",
        )

    if not settings.openrouter_api_key:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "OPENROUTER_API_KEY is not set — claim comparison "
            "cannot proceed until it is.",
        )

    file = (
        db.query(PatentFile)
        .filter(
            PatentFile.id == file_id,
            PatentFile.firm_id == current_user.firm_id,
        )
        .first()
    )
    if file is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "File not found")

    doc = (
        db.query(Document)
        .filter(
            Document.id == body.prior_art_document_id,
            Document.file_id == file_id,
            Document.firm_id == current_user.firm_id,
        )
        .first()
    )
    if doc is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Prior-art document not found in this file",
        )

    comparison = ClaimComparison(
        firm_id=current_user.firm_id,
        file_id=file_id,
        claim_text=body.claim_text,
        claim_label=body.claim_label,
        prior_art_document_id=body.prior_art_document_id,
        created_by=current_user.id,
    )
    db.add(comparison)
    db.flush()

    record_audit(
        db,
        firm_id=current_user.firm_id,
        actor=current_user,
        action="claim_comparison.create",
        target_type="claim_comparison",
        target_id=comparison.id,
        metadata={"file_id": str(file_id)},
    )
    db.commit()

    run_claim_comparison.defer(
        comparison_id=str(comparison.id),
        firm_id=str(current_user.firm_id),
    )

    return _comparison_to_out(comparison, [])


@router.get(
    "/api/files/{file_id}/claim-comparisons",
    response_model=list[ClaimComparisonSummary],
)
def list_comparisons(
    file_id: uuid.UUID,
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
) -> list[ClaimComparisonSummary]:
    """List claim comparisons for a file, newest first."""
    file = (
        db.query(PatentFile)
        .filter(
            PatentFile.id == file_id,
            PatentFile.firm_id == current_user.firm_id,
        )
        .first()
    )
    if file is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "File not found")

    comparisons = (
        db.query(ClaimComparison)
        .filter(
            ClaimComparison.file_id == file_id,
            ClaimComparison.firm_id == current_user.firm_id,
        )
        .order_by(ClaimComparison.created_at.desc())
        .all()
    )
    result = []
    for c in comparisons:
        count = (
            db.query(ClaimComparisonElement)
            .filter(ClaimComparisonElement.comparison_id == c.id)
            .count()
        )
        result.append(
            ClaimComparisonSummary(
                id=c.id,
                claim_label=c.claim_label,
                status=c.status,
                created_at=c.created_at,
                completed_at=c.completed_at,
                element_count=count,
            )
        )
    return result


@router.get(
    "/api/claim-comparisons/{comparison_id}",
    response_model=ClaimComparisonOut,
)
def get_comparison(
    comparison_id: uuid.UUID,
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
) -> ClaimComparisonOut:
    """Returns the comparison with all elements (the full claim chart)."""
    comparison = (
        db.query(ClaimComparison)
        .filter(
            ClaimComparison.id == comparison_id,
            ClaimComparison.firm_id == current_user.firm_id,
        )
        .first()
    )
    if not comparison:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Comparison not found")

    elements = (
        db.query(ClaimComparisonElement)
        .filter(ClaimComparisonElement.comparison_id == comparison.id)
        .all()
    )
    return _comparison_to_out(comparison, elements)


@router.patch(
    "/api/claim-comparison-elements/{element_id}",
    response_model=ClaimComparisonElementOut,
)
def update_element_notes(
    element_id: uuid.UUID,
    body: ClaimComparisonElementNotesUpdate,
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
) -> ClaimComparisonElementOut:
    """Update attorney notes on a claim comparison element."""
    element = (
        db.query(ClaimComparisonElement)
        .filter(
            ClaimComparisonElement.id == element_id,
            ClaimComparisonElement.firm_id == current_user.firm_id,
        )
        .first()
    )
    if element is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Element not found")

    element.notes = body.notes

    record_audit(
        db,
        firm_id=current_user.firm_id,
        actor=current_user,
        action="claim_comparison.element.notes",
        target_type="claim_comparison_element",
        target_id=element.id,
        metadata={"comparison_id": str(element.comparison_id)},
    )
    db.commit()
    return ClaimComparisonElementOut.model_validate(element)
