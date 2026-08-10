import asyncio
import json
import logging
import uuid

from app.classification import normalise_classification_code
from app.core.procrastinate import procrastinate_app
from app.models import ClassificationSuggestion

logger = logging.getLogger(__name__)


@procrastinate_app.task(name="app.tasks.suggest_classifications", queue="ai_draft", retry=2)
def suggest_classifications(
    file_id: str,
    firm_id: str,
    scheme: str,
    text: str,
    keep_rejected: bool,
) -> None:
    """Run CPC/IPC classification suggestion in the background (spec 034).

    1. If keep_rejected=False, delete previously rejected suggestions.
    2. Build a prompt with the invention text + scheme context.
    3. Call OpenRouter (settings.openrouter_text_model).
    4. Parse the LLM response into structured suggestions.
    5. Normalise each code to canonical format.
    6. Insert ClassificationSuggestion rows with status='pending'.
    """
    import app.tasks

    fid = uuid.UUID(firm_id)
    pfid = uuid.UUID(file_id)
    db = app.tasks._get_worker_session(fid)
    try:
        if not keep_rejected:
            db.query(ClassificationSuggestion).filter(
                ClassificationSuggestion.file_id == pfid,
                ClassificationSuggestion.firm_id == fid,
                ClassificationSuggestion.status == "rejected",
            ).delete(synchronize_session=False)
            db.flush()

        # Build prompt
        scheme_instruction = {
            "both": "Suggest both IPC and CPC classification codes.",
            "ipc": "Suggest IPC classification codes only.",
            "cpc": "Suggest CPC classification codes only.",
        }.get(scheme, "Suggest both IPC and CPC classification codes.")

        prompt = (
            "You are a patent classification assistant. Analyse the following "
            f"invention disclosure and suggest up to 5 candidate classification "
            f"codes. {scheme_instruction}\n\n"
            "For each code, provide:\n"
            '- "code": the full classification symbol (e.g. "C07D 203/02")\n'
            '- "title": a short human-readable title for the classification\n'
            '- "reasoning": one sentence in Turkish explaining why this code applies\n'
            '- "confidence": "high", "medium", or "low"\n'
            '- "scheme": "ipc" or "cpc"\n\n'
            "Return JSON: {\"suggestions\": [{\"code\": ..., \"title\": ..., "
            "\"reasoning\": ..., \"confidence\": ..., \"scheme\": ...}]}\n"
            "Do not invent classifications not supported by the text.\n\n"
            f"Invention disclosure:\n{text}"
        )

        try:
            text_output, _ = asyncio.run(app.tasks.generate(prompt))
            parsed = json.loads(text_output)
            raw_suggestions = parsed.get("suggestions", [])
        except (json.JSONDecodeError, KeyError, TypeError) as exc:
            logger.warning("Classification LLM response parse failed: %s", exc)
            raw_suggestions = []
        except Exception as exc:
            logger.warning("Classification LLM call failed: %s", exc)
            raise

        for raw in raw_suggestions:
            try:
                code = normalise_classification_code(raw.get("code", ""))
            except ValueError as exc:
                logger.warning("Skipping invalid code %r: %s", raw.get("code"), exc)
                continue

            suggestion_scheme = raw.get("scheme", "").lower()
            if scheme == "both":
                if suggestion_scheme not in ("ipc", "cpc"):
                    logger.warning("Skipping suggestion with invalid scheme: %r", suggestion_scheme)
                    continue
            elif scheme in ("ipc", "cpc"):
                suggestion_scheme = scheme

            confidence = raw.get("confidence", "low").lower()
            if confidence not in ("high", "medium", "low"):
                confidence = "low"

            suggestion = ClassificationSuggestion(
                firm_id=fid,
                file_id=pfid,
                scheme=suggestion_scheme,
                code=code,
                code_title=raw.get("title"),
                reasoning=raw.get("reasoning"),
                confidence=confidence,
                status="pending",
                model_used=app.tasks.settings.openrouter_text_model,
            )
            db.add(suggestion)

        db.commit()

    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
