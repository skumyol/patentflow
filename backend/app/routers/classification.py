"""CPC/IPC classification suggestion router (spec 034).

Staff-only endpoints for LLM-assisted classification of invention
disclosures. Suggestions run asynchronously via procrastinate — the
POST endpoint returns 202 with a task_id, and the frontend polls
GET until suggestions appear.
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.audit import record_audit
from app.core.database import get_db
from app.core.settings import settings
from app.models import ClassificationSuggestion, Document, PatentFile
from app.schemas import (
    ClassificationSuggestRequest,
    ClassificationSuggestResponse,
    ClassificationSuggestionOut,
    ClassificationSuggestionReview,
    FileClassificationOut,
)
from app.security import CurrentUser, require_staff
from app.tasks import suggest_classifications

router = APIRouter(tags=["classification"])


def _resolve_text(
    db: Session, file: PatentFile, text_source: str, text_override: str | None
) -> str:
    """Resolve the input text for classification based on text_source."""
    if text_source == "override":
        if not text_override or not text_override.strip():
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "text_override is required when text_source='override'",
            )
        return text_override.strip()

    if text_source == "document":
        doc = (
            db.query(Document)
            .filter(
                Document.file_id == file.id,
                Document.firm_id == file.firm_id,
                Document.ocr_text.isnot(None),
            )
            .order_by(Document.upload_date.desc())
            .first()
        )
        if doc is None or not doc.ocr_text:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "No OCR'd document found for this file. "
                "Upload a description document first or use text_source='file'.",
            )
        return doc.ocr_text

    # Default: "file" — uses title (PatentFile has no abstract field)
    if not file.title:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "File has no title. "
            "Use text_source='document' or text_source='override'.",
        )
    return file.title


@router.post(
    "/api/files/{file_id}/classification/suggest",
    response_model=ClassificationSuggestResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def suggest(
    file_id: uuid.UUID,
    body: ClassificationSuggestRequest,
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
) -> ClassificationSuggestResponse:
    """Trigger async LLM classification suggestion. Returns 202 with task_id."""
    if not settings.openrouter_api_key:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "OPENROUTER_API_KEY is not set — classification suggestion "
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

    text = _resolve_text(db, file, body.text_source, body.text_override)

    record_audit(
        db,
        firm_id=current_user.firm_id,
        actor=current_user,
        action="classification.suggest",
        target_type="classification_suggestion",
        target_id=file_id,
        metadata={
            "scheme": body.scheme,
            "text_source": body.text_source,
            "keep_rejected": body.keep_rejected,
        },
    )
    db.commit()

    result = suggest_classifications.defer(
        file_id=str(file_id),
        firm_id=str(current_user.firm_id),
        scheme=body.scheme,
        text=text,
        keep_rejected=body.keep_rejected,
    )

    # procrastinate defer() returns the job id (int)
    return ClassificationSuggestResponse(task_id=str(result))


@router.get(
    "/api/files/{file_id}/classification/suggestions",
    response_model=list[ClassificationSuggestionOut],
)
def list_suggestions(
    file_id: uuid.UUID,
    suggestion_status: str | None = Query(None, alias="status"),
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
) -> list[ClassificationSuggestionOut]:
    """List classification suggestions for a file, newest first."""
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

    query = db.query(ClassificationSuggestion).filter(
        ClassificationSuggestion.file_id == file_id,
        ClassificationSuggestion.firm_id == current_user.firm_id,
    )
    if suggestion_status:
        query = query.filter(ClassificationSuggestion.status == suggestion_status)
    suggestions = query.order_by(ClassificationSuggestion.created_at.desc()).all()
    return [ClassificationSuggestionOut.model_validate(s) for s in suggestions]


@router.patch(
    "/api/classification-suggestions/{suggestion_id}",
    response_model=ClassificationSuggestionOut,
)
def review_suggestion(
    suggestion_id: uuid.UUID,
    body: ClassificationSuggestionReview,
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
) -> ClassificationSuggestionOut:
    """Accept or reject a classification suggestion.

    On accept: adds the code to patent_files.ipc_classes or cpc_classes
    (deduplicated). On reject: does not modify patent_files.
    """
    suggestion = (
        db.query(ClassificationSuggestion)
        .filter(
            ClassificationSuggestion.id == suggestion_id,
            ClassificationSuggestion.firm_id == current_user.firm_id,
        )
        .first()
    )
    if suggestion is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Suggestion not found")

    suggestion.status = body.status
    suggestion.reviewed_at = datetime.now(UTC)
    suggestion.reviewed_by = current_user.id

    if body.status == "accepted":
        file = (
            db.query(PatentFile)
            .filter(
                PatentFile.id == suggestion.file_id,
                PatentFile.firm_id == current_user.firm_id,
            )
            .first()
        )
        if file:
            if suggestion.scheme == "ipc":
                classes = list(file.ipc_classes)
                if suggestion.code not in classes:
                    classes.append(suggestion.code)
                    file.ipc_classes = classes
            elif suggestion.scheme == "cpc":
                classes = list(file.cpc_classes)
                if suggestion.code not in classes:
                    classes.append(suggestion.code)
                    file.cpc_classes = classes

    record_audit(
        db,
        firm_id=current_user.firm_id,
        actor=current_user,
        action="classification.review",
        target_type="classification_suggestion",
        target_id=suggestion.id,
        metadata={
            "status": body.status,
            "scheme": suggestion.scheme,
            "code": suggestion.code,
        },
    )
    db.commit()
    return ClassificationSuggestionOut.model_validate(suggestion)


@router.get(
    "/api/files/{file_id}/classification",
    response_model=FileClassificationOut,
)
def get_classification(
    file_id: uuid.UUID,
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
) -> FileClassificationOut:
    """Returns the accepted IPC and CPC codes stored on the matter."""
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

    return FileClassificationOut(
        ipc_classes=list(file.ipc_classes),
        cpc_classes=list(file.cpc_classes),
    )
