"""Procrastinate task definitions for OCR processing and AI draft generation.

Per ADR-0002: Postgres LISTEN/NOTIFY-backed queue, no Redis.
Per ADR-0004: every task touching a tenant-scoped table must take
firm_id explicitly and SET LOCAL app.firm_id itself — the worker
has no HTTP request/JWT to derive it from.
"""

import logging
import uuid
from dataclasses import asdict

from procrastinate import App as ProcrastinateApp
from procrastinate import PsycopgConnector
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.ai_draft import UnknownTemplateError, build_prompt, generate
from app.core.database import engine
from app.core.settings import settings
from app.extraction import create_deadline_from_extraction, extract
from app.models import AIDraft, Document, PatentFile
from app.storage import LocalDiskStorage
from app.vision import Qwen35Encoder
from app.websocket import notify_document_processed, notify_draft_ready

logger = logging.getLogger(__name__)

procrastinate_app = ProcrastinateApp(
    connector=PsycopgConnector(
        conninfo=settings.procrastinate_database_url,
    ),
    worker_defaults={"queues": ["ocr_high", "ai_draft"]},
)

_encoder = Qwen35Encoder()
_storage = LocalDiskStorage(settings.storage_root)


_SET_FIRM_ID = text("SELECT set_config('app.firm_id', :fid, true)")


def _get_worker_session(firm_id: uuid.UUID) -> Session:
    """Create a session for a background task and set app.firm_id
    for RLS before any query runs (ADR-0004). Reuses the app's shared
    engine/pool -- creating a fresh engine per task call (as this used to)
    leaks a connection pool every single invocation."""
    session = Session(engine)
    session.execute(_SET_FIRM_ID, {"fid": str(firm_id)})
    return session


@procrastinate_app.task(queue="ocr_high", retry=3)
def process_document_ocr(document_id: str, firm_id: str) -> None:
    """OCR pipeline: load document bytes → encode via Qwen3.5-9B →
    store OCR text → run extraction → create deadline if applicable.
    On any exception: mark as failed with error message, re-raise
    so Procrastinate's retry policy applies."""
    db = _get_worker_session(uuid.UUID(firm_id))
    try:
        doc = db.get_one(Document, uuid.UUID(document_id))
        file = db.get_one(PatentFile, doc.file_id)

        image_bytes = _storage.get(doc.storage_key)
        result = _encoder.encode_sync(image_bytes)  # see note below

        doc.ocr_text = result["text"]
        doc.processed_status = "processed"
        doc.processing_error = None

        parsed = extract(result["text"])
        doc.extracted_data = asdict(parsed)
        doc.extracted_data_version = 1

        deadline = create_deadline_from_extraction(file.id, parsed)
        if deadline:
            db.add(deadline)

        db.commit()
        notify_document_processed(str(firm_id), str(document_id), "processed")
    except Exception as exc:
        db.rollback()
        db.execute(_SET_FIRM_ID, {"fid": str(firm_id)})
        doc = db.get_one(Document, document_id)
        doc.processed_status = "failed"
        doc.processing_error = str(exc)
        db.commit()
        notify_document_processed(str(firm_id), str(document_id), "failed")
        raise
    finally:
        db.close()


@procrastinate_app.task(queue="ai_draft", retry=2)
def generate_ai_draft(
    draft_id: str,
    file_id: str,
    firm_id: str,
    template_name: str,
    params: dict,
) -> None:
    """AI draft generation: build prompt from template + file context →
    call OpenRouter text model → persist output. On failure: mark
    draft as failed, re-raise for retry."""
    import asyncio

    db = _get_worker_session(uuid.UUID(firm_id))
    try:
        draft = db.get_one(AIDraft, uuid.UUID(draft_id))
        file = db.get_one(PatentFile, uuid.UUID(file_id))

        prompt = build_prompt(template_name, file, params)
        output_text, token_usage = asyncio.run(generate(prompt))

        draft.output_text = output_text
        draft.token_usage = token_usage
        draft.model_used = settings.openrouter_text_model
        draft.status = "ready"
        db.commit()

        notify_draft_ready(str(firm_id), str(draft_id), str(file_id))
    except UnknownTemplateError as exc:
        db.rollback()
        db.execute(_SET_FIRM_ID, {"fid": str(firm_id)})
        draft = db.get_one(AIDraft, draft_id)
        draft.status = "failed"
        draft.output_text = str(exc)
        db.commit()
        notify_draft_ready(str(firm_id), str(draft_id), str(file_id), "failed")
        raise
    except Exception:
        db.rollback()
        db.execute(_SET_FIRM_ID, {"fid": str(firm_id)})
        draft = db.get_one(AIDraft, draft_id)
        draft.status = "failed"
        db.commit()
        notify_draft_ready(str(firm_id), str(draft_id), str(file_id), "failed")
        raise
    finally:
        db.close()
