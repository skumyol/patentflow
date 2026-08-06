"""File CRUD + document upload routes.

Per spec 002-document-crud-storage.md: PatentFile CRUD firm-scoped
via RLS. Document upload validates content-type and size before
writing to disk or DB, then enqueues the OCR task.
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.settings import settings
from app.models import Document, PatentFile
from app.schemas import (
    DeadlineOut,
    DocumentOut,
    PatentFileCreate,
    PatentFileDetailOut,
    PatentFileOut,
    PatentFileUpdate,
)
from app.security import CurrentUser, get_current_user
from app.storage import LocalDiskStorage, make_storage_key

router = APIRouter(tags=["files"])

_storage = LocalDiskStorage(settings.storage_root)


@router.get("/files", response_model=list[PatentFileOut])
def list_files(
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return db.query(PatentFile).order_by(PatentFile.created_at.desc()).all()


@router.post("/files", response_model=PatentFileOut, status_code=status.HTTP_201_CREATED)
def create_file(
    body: PatentFileCreate,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    file = PatentFile(
        firm_id=current_user.firm_id,
        application_no=body.application_no,
        title=body.title,
        filing_date=body.filing_date,
        priority_date=body.priority_date,
        applicant=body.applicant,
        inventor=body.inventor,
    )
    db.add(file)
    db.flush()
    return file


@router.get("/files/{file_id}", response_model=PatentFileDetailOut)
def get_file(
    file_id: uuid.UUID,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    file = db.get(PatentFile, file_id)
    if file is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dosya bulunamadı.")
    documents = db.query(Document).filter(Document.file_id == file_id).all()
    from app.models import Deadline
    deadlines = db.query(Deadline).filter(Deadline.file_id == file_id).all()
    return PatentFileDetailOut(
        id=file.id,
        application_no=file.application_no,
        title=file.title,
        status=file.status,
        filing_date=file.filing_date,
        applicant=file.applicant,
        inventor=file.inventor,
        created_at=file.created_at,
        documents=[DocumentOut.model_validate(d) for d in documents],
        deadlines=[DeadlineOut.model_validate(d) for d in deadlines],
    )


@router.patch("/files/{file_id}", response_model=PatentFileOut)
def update_file(
    file_id: uuid.UUID,
    body: PatentFileUpdate,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    file = db.get(PatentFile, file_id)
    if file is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dosya bulunamadı.")
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(file, field, value)
    db.flush()
    return file


@router.post(
    "/files/{file_id}/documents",
    response_model=DocumentOut,
    status_code=status.HTTP_201_CREATED,
)
async def upload_document(
    file_id: uuid.UUID,
    file: UploadFile,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    patent_file = db.get(PatentFile, file_id)
    if patent_file is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dosya bulunamadı.")

    content_type = file.content_type or ""
    if content_type not in settings.allowed_upload_content_types:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Desteklenmeyen dosya türü: {content_type}.",
        )

    data = await file.read()
    if len(data) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Dosya çok büyük. Maksimum: {settings.max_upload_bytes // (1024 * 1024)}MB.",
        )

    storage_key = make_storage_key(file.filename)
    _storage.save(storage_key, data)

    doc = Document(
        firm_id=current_user.firm_id,
        file_id=file_id,
        document_type="official_letter",
        original_filename=file.filename,
        storage_key=storage_key,
        uploaded_by=current_user.id,
        processed_status="pending",
    )
    db.add(doc)
    db.flush()

    # The task object, not configure_task("process_document_ocr") -- see the
    # matching comment in routers/drafts.py. The bare name does not match the
    # registered "app.tasks.process_document_ocr", so every upload enqueued a
    # job the worker could not import and no document was ever OCR'd.
    from app.tasks import process_document_ocr

    process_document_ocr.configure(
        queue="ocr_high",
        lock="document_" + str(doc.id),
    ).defer(
        document_id=str(doc.id),
        firm_id=str(current_user.firm_id),
    )

    return doc
