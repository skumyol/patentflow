"""Prior-art search router (spec 033).

Staff-only endpoints for submitting semantic prior-art searches against
the TR patent corpus. Searches run asynchronously via procrastinate —
the POST endpoint returns immediately with status='pending', and the
frontend polls GET until status='completed' or 'failed'.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.audit import record_audit
from app.core.database import get_db
from app.models import PatentCorpus, PriorArtResult, PriorArtSearch
from app.schemas import (
    CorpusStatsOut,
    PriorArtResultOut,
    PriorArtResultUpdate,
    PriorArtSearchCreate,
    PriorArtSearchOut,
    PriorArtSearchSummary,
)
from app.security import CurrentUser, require_staff
from app.tasks import run_prior_art_search

router = APIRouter(tags=["prior-art"])


@router.post(
    "/api/prior-art/searches",
    response_model=PriorArtSearchOut,
    status_code=status.HTTP_201_CREATED,
)
def create_search(
    body: PriorArtSearchCreate,
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
) -> PriorArtSearchOut:
    """Submit a prior-art search. Creates the search record with
    status='pending' and enqueues a background task. Returns immediately."""
    if len(body.query_text.strip()) < 50:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "query_text must be at least 50 characters",
        )

    search = PriorArtSearch(
        firm_id=current_user.firm_id,
        file_id=body.file_id,
        query_text=body.query_text,
        created_by=current_user.id,
    )
    db.add(search)
    db.flush()

    record_audit(
        db,
        firm_id=current_user.firm_id,
        actor=current_user,
        action="prior_art.search.create",
        target_type="prior_art_search",
        target_id=search.id,
        metadata={"file_id": str(body.file_id) if body.file_id else None},
    )
    db.commit()

    # Enqueue background task
    run_prior_art_search.defer(
        search_id=str(search.id),
        firm_id=str(current_user.firm_id),
    )

    return PriorArtSearchOut(
        id=search.id,
        file_id=search.file_id,
        query_text=search.query_text,
        extracted_keywords=[],
        extracted_classes=[],
        status=search.status,
        result_count=0,
        novelty_risk=None,
        risk_summary=None,
        error_message=None,
        created_at=search.created_at,
        completed_at=None,
        results=[],
    )


@router.get(
    "/api/prior-art/searches",
    response_model=list[PriorArtSearchSummary],
)
def list_searches(
    file_id: uuid.UUID | None = Query(None),
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
) -> list[PriorArtSearchSummary]:
    """List searches for the firm, optionally filtered by file_id.
    Sorted by created_at descending."""
    query = db.query(PriorArtSearch).filter(
        PriorArtSearch.firm_id == current_user.firm_id
    )
    if file_id:
        query = query.filter(PriorArtSearch.file_id == file_id)
    searches = query.order_by(PriorArtSearch.created_at.desc()).all()
    return [PriorArtSearchSummary.model_validate(s) for s in searches]


@router.get(
    "/api/prior-art/searches/{search_id}",
    response_model=PriorArtSearchOut,
)
def get_search(
    search_id: uuid.UUID,
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
) -> PriorArtSearchOut:
    """Returns the search with all results, sorted by rank."""
    search = (
        db.query(PriorArtSearch)
        .filter(
            PriorArtSearch.id == search_id,
            PriorArtSearch.firm_id == current_user.firm_id,
        )
        .first()
    )
    if not search:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Search not found")

    results = (
        db.query(PriorArtResult)
        .filter(PriorArtResult.search_id == search.id)
        .order_by(PriorArtResult.rank)
        .all()
    )

    return PriorArtSearchOut(
        id=search.id,
        file_id=search.file_id,
        query_text=search.query_text,
        extracted_keywords=search.extracted_keywords or [],
        extracted_classes=search.extracted_classes or [],
        status=search.status,
        result_count=search.result_count,
        novelty_risk=search.novelty_risk,
        risk_summary=search.risk_summary,
        error_message=search.error_message,
        created_at=search.created_at,
        completed_at=search.completed_at,
        results=[PriorArtResultOut.model_validate(r) for r in results],
    )


@router.patch(
    "/api/prior-art/results/{result_id}",
    response_model=PriorArtResultOut,
)
def update_result(
    result_id: uuid.UUID,
    body: PriorArtResultUpdate,
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
) -> PriorArtResultOut:
    """Update a result's relevance assessment and notes.
    Sets reviewed=True. Records an audit event."""
    result = (
        db.query(PriorArtResult)
        .filter(
            PriorArtResult.id == result_id,
            PriorArtResult.firm_id == current_user.firm_id,
        )
        .first()
    )
    if not result:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Result not found")

    if body.relevant is not None:
        result.relevant = body.relevant
    if body.notes is not None:
        result.notes = body.notes
    result.reviewed = True

    record_audit(
        db,
        firm_id=current_user.firm_id,
        actor=current_user,
        action="prior_art.result.review",
        target_type="prior_art_result",
        target_id=result.id,
        metadata={"relevant": result.relevant},
    )
    db.commit()
    return PriorArtResultOut.model_validate(result)


@router.get(
    "/api/prior-art/corpus-stats",
    response_model=CorpusStatsOut,
)
def get_corpus_stats(
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
) -> CorpusStatsOut:
    """Returns corpus statistics for the admin UI."""
    total = db.query(func.count(PatentCorpus.id)).scalar() or 0
    embedded = (
        db.query(func.count(PatentCorpus.id))
        .filter(PatentCorpus.embedded_at.isnot(None))
        .scalar()
        or 0
    )
    last_sync = (
        db.query(func.max(PatentCorpus.corpus_synced_at)).scalar()
    )
    return CorpusStatsOut(
        total_patents=total,
        embedded_count=embedded,
        last_sync_at=last_sync,
    )
