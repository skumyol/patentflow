"""AI draft routes: create + list drafts per file.

Per spec 005-ai-drafts.md: draft created with status='pending',
then the generate_ai_draft Procrastinate task fills in the output.
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import AIDraft, PatentFile
from app.schemas import DraftCreate, DraftOut
from app.security import CurrentUser, get_current_user

router = APIRouter(tags=["drafts"])


@router.get(
    "/files/{file_id}/drafts",
    response_model=list[DraftOut],
)
def list_drafts(
    file_id: uuid.UUID,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    patent_file = db.get(PatentFile, file_id)
    if patent_file is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dosya bulunamadı.")
    return (
        db.query(AIDraft)
        .filter(AIDraft.file_id == file_id)
        .order_by(AIDraft.created_at.desc())
        .all()
    )


@router.post(
    "/files/{file_id}/drafts",
    response_model=DraftOut,
    status_code=status.HTTP_201_CREATED,
)
def create_draft(
    file_id: uuid.UUID,
    body: DraftCreate,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    patent_file = db.get(PatentFile, file_id)
    if patent_file is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dosya bulunamadı.")

    draft = AIDraft(
        firm_id=current_user.firm_id,
        file_id=file_id,
        template_name=body.template_name,
        input_params=body.params,
        status="pending",
        created_by=current_user.id,
    )
    db.add(draft)
    db.flush()

    # The task object, not configure_task("generate_ai_draft"): @app.task
    # registers under the fully qualified name ("app.tasks.generate_ai_draft"),
    # so deferring the bare name enqueued a job the worker could not import --
    # it failed with TaskNotFound and the draft sat on "pending" forever.
    # Going through the object means the name can never drift again.
    from app.tasks import generate_ai_draft

    generate_ai_draft.configure(
        queue="ai_draft",
        lock="draft_" + str(draft.id),
    ).defer(
        draft_id=str(draft.id),
        file_id=str(file_id),
        firm_id=str(current_user.firm_id),
        template_name=body.template_name,
        params=body.params,
    )

    return draft
