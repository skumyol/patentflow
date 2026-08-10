"""Procrastinate task definitions for OCR processing, AI draft generation,
ETEBS tebliğ ingestion (ADR-0012 two-phase), and outbound email/SMS.

Per ADR-0002: Postgres LISTEN/NOTIFY-backed queue, no Redis.
Per ADR-0004: every task touching a tenant-scoped table must take
firm_id explicitly and SET LOCAL app.firm_id itself — the worker
has no HTTP request/JWT to derive it from.

This package's ``__init__`` re-exports shared utilities (``_storage``,
``_encoder``, ``_get_worker_session``, ``settings``, ``generate``, etc.)
so that task submodules can access them through the ``app.tasks``
namespace (``import app.tasks; app.tasks.generate(...)``). This is
required for ``unittest.mock.patch("app.tasks.generate", ...)`` in
tests to patch the object the task functions actually call.
"""

import logging
import uuid

from sqlalchemy.orm import Session

from app.ai_draft import build_prompt as build_prompt
from app.ai_draft import draft_system_prompt as draft_system_prompt
from app.ai_draft import generate as generate
from app.ai_draft import safety_check as safety_check
from app.audit import record_audit as record_audit
from app.core.database import engine
from app.core.procrastinate import procrastinate_app as procrastinate_app
from app.core.settings import settings as settings
from app.etebs import ETEBSClient
from app.storage import LocalDiskStorage
from app.vision import Qwen35Encoder
from app.websocket import (
    notify_document_processed as notify_document_processed,
)
from app.websocket import notify_draft_ready as notify_draft_ready

logger = logging.getLogger(__name__)

_encoder = Qwen35Encoder()
_storage = LocalDiskStorage(settings.storage_root)

_SET_FIRM_ID_TEXT = "SELECT set_config('app.firm_id', :fid, true)"


def _get_worker_session(firm_id: uuid.UUID) -> Session:
    """Create a session for a background task and set app.firm_id
    for RLS before any query runs (ADR-0004). Reuses the app's shared
    engine/pool -- creating a fresh engine per task call (as this used to)
    leaks a connection pool every single invocation."""
    from sqlalchemy import text

    session = Session(engine)
    session.execute(text(_SET_FIRM_ID_TEXT), {"fid": str(firm_id)})
    return session


# --- ETEBS helpers (used by app.tasks.etebs via app.tasks.X) ---

async def _fetch_notifications(token: str) -> list:
    """Fetch daily notifications from ETEBS."""
    async with ETEBSClient(token, base_url=settings.etebs_base_url) as client:
        return await client.get_daily_notifications()


async def _fetch_document(token: str, evrak_no: str) -> list:
    """Download a specific tebliğ document from ETEBS."""
    async with ETEBSClient(token, base_url=settings.etebs_base_url) as client:
        return await client.download_document(evrak_no)


# Import task modules to trigger @app.task registration.
# E402: these imports must come after the shared utilities above.
from app.tasks.ai_drafts import generate_ai_draft as generate_ai_draft  # noqa: E402
from app.tasks.claim_comparison import (  # noqa: E402
    run_claim_comparison as run_claim_comparison,
)
from app.tasks.classification import (  # noqa: E402
    suggest_classifications as suggest_classifications,
)
from app.tasks.corpus_sync import sync_patent_corpus as sync_patent_corpus  # noqa: E402
from app.tasks.etebs import (  # noqa: E402
    _find_or_create_file as _find_or_create_file,
    fetch_and_persist_etebs as fetch_and_persist_etebs,
    process_etebs_downloads as process_etebs_downloads,
)
from app.tasks.messaging import send_email_task as send_email_task  # noqa: E402
from app.tasks.messaging import send_sms_task as send_sms_task  # noqa: E402
from app.tasks.ocr import process_document_ocr as process_document_ocr  # noqa: E402
from app.tasks.prior_art import (  # noqa: E402
    _espacenet_url as _espacenet_url,
    _simple_keyword_extract as _simple_keyword_extract,
    run_prior_art_search as run_prior_art_search,
)
from app.tasks.reminders import (  # noqa: E402
    send_deadline_reminders as send_deadline_reminders,
)
