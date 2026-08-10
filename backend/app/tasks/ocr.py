import logging
import uuid
from dataclasses import asdict

from app.core.procrastinate import procrastinate_app
from app.extraction import create_deadline_from_extraction, extract
from app.models import Document, PatentFile
from app.tasks.shared import _SET_FIRM_ID

logger = logging.getLogger(__name__)


@procrastinate_app.task(name="app.tasks.process_document_ocr", queue="ocr_high", retry=3)
def process_document_ocr(document_id: str, firm_id: str) -> None:
    """OCR pipeline: load document bytes → encode via Qwen3.5-9B →
    store OCR text → run extraction → create deadline if applicable.
    On any exception: mark as failed with error message, re-raise
    so Procrastinate's retry policy applies."""
    import app.tasks

    db = app.tasks._get_worker_session(uuid.UUID(firm_id))
    try:
        doc = db.get_one(Document, uuid.UUID(document_id))
        file = db.get_one(PatentFile, doc.file_id)

        image_bytes = app.tasks._storage.get(doc.storage_key)
        result = app.tasks._encoder.encode_sync(image_bytes)  # see note below

        doc.ocr_text = result["text"]
        doc.processed_status = "processed"
        doc.processing_error = None

        parsed = extract(result["text"])
        doc.extracted_data = asdict(parsed)
        doc.extracted_data_version = 1

        deadline = create_deadline_from_extraction(
            file.id, parsed, file, db=db, firm_id=uuid.UUID(firm_id)
        )
        if deadline:
            db.add(deadline)
            db.flush()  # populate deadline.id before recording the audit row
            app.tasks.record_audit(
                db,
                firm_id=uuid.UUID(firm_id),
                actor=None,
                action="deadline.create",
                target_type="deadline",
                target_id=deadline.id,
                metadata={
                    "source": "extraction",
                    "document_id": str(document_id),
                    "file_id": str(file.id),
                    "deadline_type": deadline.deadline_type,
                },
            )

        db.commit()
        app.tasks.notify_document_processed(str(firm_id), str(document_id), "processed")
    except Exception as exc:
        db.rollback()
        db.execute(_SET_FIRM_ID, {"fid": str(firm_id)})
        doc = db.get_one(Document, document_id)
        doc.processed_status = "failed"
        doc.processing_error = str(exc)
        db.commit()
        app.tasks.notify_document_processed(str(firm_id), str(document_id), "failed")
        raise
    finally:
        db.close()
