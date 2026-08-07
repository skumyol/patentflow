"""AI draft routes: create + list + review drafts per file.

Per spec 005-ai-drafts.md: draft created with status='pending',
then the generate_ai_draft Procrastinate task fills in the output.
Per spec 016-draft-review-workflow.md: a ready draft can be edited,
approved, or rejected via PATCH /drafts/{id}.
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.audit import record_audit
from app.core.database import get_db
from app.models import AIDraft, PatentFile
from app.schemas import DraftCreate, DraftOut, DraftUpdate
from app.security import CurrentUser, require_staff

router = APIRouter(tags=["drafts"])


@router.get(
    "/files/{file_id}/drafts",
    response_model=list[DraftOut],
)
def list_drafts(
    file_id: uuid.UUID,
    current_user: CurrentUser = Depends(require_staff),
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
    current_user: CurrentUser = Depends(require_staff),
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

    record_audit(
        db,
        firm_id=current_user.firm_id,
        actor=current_user,
        action="draft.create",
        target_type="ai_draft",
        target_id=draft.id,
        metadata={"file_id": str(file_id), "template_name": body.template_name},
    )
    return draft


@router.get(
    "/drafts/{draft_id}",
    response_model=DraftOut,
)
def get_draft(
    draft_id: uuid.UUID,
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
):
    """Fetch a single draft by id (spec 016). RLS scopes by firm_id, so a
    cross-firm request gets 404, not a leak."""
    draft = db.get(AIDraft, draft_id)
    if draft is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Taslak bulunamadı.")
    return draft


@router.patch(
    "/drafts/{draft_id}",
    response_model=DraftOut,
)
def update_draft(
    draft_id: uuid.UUID,
    body: DraftUpdate,
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
):
    """Edit, approve, or reject a draft (spec 016).

    - `output_text` alone: save an in-progress edit, status stays ready.
    - `status="approved"`: mark approved. If `output_text` is also sent, the
      edited text is what gets approved -- atomically, in the same transaction.
    - `status="rejected"`: mark rejected.
    - Approve/reject require the draft to be `ready` or already `approved`
      (re-approving after a further edit). A `pending` or `failed` draft
      cannot be reviewed -- 409.
    """
    draft = db.get(AIDraft, draft_id)
    if draft is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Taslak bulunamadı.")

    if body.status is not None:
        # Approve/reject: only from ready or (for re-approve) approved.
        if draft.status not in ("ready", "approved"):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Taslak henüz hazır değil.",
            )

        edited = body.output_text is not None and body.output_text != draft.output_text
        if body.output_text is not None:
            draft.output_text = body.output_text
        draft.status = body.status

        record_audit(
            db,
            firm_id=current_user.firm_id,
            actor=current_user,
            action=f"draft.{body.status}",
            target_type="ai_draft",
            target_id=draft.id,
            metadata={"template_name": draft.template_name, "edited": edited},
        )
    elif body.output_text is not None:
        # Save edit without status change -- intermediate state, not audited.
        draft.output_text = body.output_text

    db.flush()
    return draft
