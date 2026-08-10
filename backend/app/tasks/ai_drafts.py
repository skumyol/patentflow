import asyncio
import logging
import uuid

from app.ai_draft import UnknownTemplateError
from app.core.procrastinate import procrastinate_app
from app.models import AIDraft, PatentFile
from app.tasks.shared import _SET_FIRM_ID

logger = logging.getLogger(__name__)


@procrastinate_app.task(name="app.tasks.generate_ai_draft", queue="ai_draft", retry=2)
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
    import app.tasks

    db = app.tasks._get_worker_session(uuid.UUID(firm_id))
    try:
        draft = db.get_one(AIDraft, uuid.UUID(draft_id))
        file = db.get_one(PatentFile, uuid.UUID(file_id))

        prompt = app.tasks.build_prompt(template_name, file, params)
        output_text, token_usage = asyncio.run(app.tasks.generate(prompt))

        draft.output_text = output_text
        draft.token_usage = token_usage
        draft.model_used = app.tasks.settings.openrouter_text_model
        draft.status = "ready"
        db.commit()

        app.tasks.notify_draft_ready(str(firm_id), str(draft_id), str(file_id))
    except UnknownTemplateError as exc:
        db.rollback()
        db.execute(_SET_FIRM_ID, {"fid": str(firm_id)})
        draft = db.get_one(AIDraft, draft_id)
        draft.status = "failed"
        draft.output_text = str(exc)
        db.commit()
        app.tasks.notify_draft_ready(str(firm_id), str(draft_id), str(file_id), "failed")
        raise
    except Exception:
        db.rollback()
        db.execute(_SET_FIRM_ID, {"fid": str(firm_id)})
        draft = db.get_one(AIDraft, draft_id)
        draft.status = "failed"
        db.commit()
        app.tasks.notify_draft_ready(str(firm_id), str(draft_id), str(file_id), "failed")
        raise
    finally:
        db.close()
