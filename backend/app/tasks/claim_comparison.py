import asyncio
import json
import logging
import uuid
from datetime import UTC, datetime

from app.core.procrastinate import procrastinate_app
from app.models import ClaimComparison, ClaimComparisonElement, Document
from app.tasks.shared import _SET_FIRM_ID

logger = logging.getLogger(__name__)


@procrastinate_app.task(name="app.tasks.run_claim_comparison", queue="ai_draft", retry=2)
def run_claim_comparison(comparison_id: str, firm_id: str) -> None:
    """Run claim comparison in the background (spec 035).

    Architecture: FiNE-Patents workflow (decompose → retrieve → reason)

    1. Load comparison + prior-art document OCR text.
    2. Decompose claim into elements via LLM.
    3. Single batched comparison call: all elements + prior-art text.
    4. Verify source snippets are actual substrings of the prior art.
    5. Create ClaimComparisonElement rows.
    6. Set status='completed'. On failure: status='failed'.
    """
    import app.tasks

    fid = uuid.UUID(firm_id)
    cid = uuid.UUID(comparison_id)
    db = app.tasks._get_worker_session(fid)
    try:
        comparison = db.get_one(ClaimComparison, cid)
        doc = db.get_one(Document, comparison.prior_art_document_id)
        prior_art_text = doc.ocr_text or ""

        if not prior_art_text.strip():
            comparison.status = "failed"
            comparison.error_message = "Prior-art document has no OCR text"
            comparison.completed_at = datetime.now(UTC)
            db.commit()
            return

        # Step 1: Decompose claim into elements
        decomp_prompt = (
            "You are a patent claim analysis assistant. Decompose the "
            "following patent claim into its constituent elements/"
            "limitations. Each element should be a distinct feature or "
            "component of the claim. Return JSON: "
            '{"elements": [{"text": "...", "order": 1}, ...]}\n\n'
            f"Claim text:\n{comparison.claim_text}"
        )

        try:
            decomp_output, _ = asyncio.run(app.tasks.generate(decomp_prompt))
            parsed = json.loads(decomp_output)
            elements = parsed.get("elements", [])
        except (json.JSONDecodeError, KeyError, TypeError) as exc:
            logger.warning("Claim decomposition failed: %s", exc)
            comparison.status = "failed"
            comparison.error_message = f"Decomposition failed: {exc}"
            comparison.completed_at = datetime.now(UTC)
            db.commit()
            return

        if not elements:
            comparison.status = "failed"
            comparison.error_message = "No elements decomposed from claim"
            comparison.completed_at = datetime.now(UTC)
            db.commit()
            return

        # Step 2: Single batched comparison call
        elements_json = json.dumps(
            [{"text": e.get("text", ""), "order": e.get("order", i + 1)}
             for i, e in enumerate(elements)],
            ensure_ascii=False,
        )

        compare_prompt = (
            "You are a patent claim comparison assistant. For each claim "
            "element, assess whether the prior-art document discloses it.\n\n"
            "For each element, return:\n"
            '- "order": the element order number\n'
            '- "verdict": "found", "not_found", or "partial"\n'
            '- "confidence": "high" (exact disclosure), "medium" (inferred), '
            '"low" (arguable/implicit)\n'
            '- "source_snippet": exact text from the prior art that discloses '
            'the element, or null if not_found\n'
            '- "reasoning": one sentence in Turkish explaining the verdict\n'
            '- "argument_opportunity": potential argument for the attorney '
            "in Turkish, or null\n\n"
            "CRITICAL: source_snippet must be EXACT text copied from the "
            "prior art. Do not paraphrase. If you cannot find exact text, "
            'set verdict to "not_found" and source_snippet to null.\n\n'
            f"Claim elements:\n{elements_json}\n\n"
            f"Prior-art document:\n{prior_art_text[:8000]}"
        )

        try:
            compare_output, _ = asyncio.run(app.tasks.generate(compare_prompt))
            parsed = json.loads(compare_output)
            results = parsed.get("results", parsed.get("elements", []))
        except (json.JSONDecodeError, KeyError, TypeError) as exc:
            logger.warning("Claim comparison failed: %s", exc)
            comparison.status = "failed"
            comparison.error_message = f"Comparison failed: {exc}"
            comparison.completed_at = datetime.now(UTC)
            db.commit()
            return

        # Step 3: Create elements with snippet verification
        for i, result in enumerate(results):
            element_text = ""
            for e in elements:
                if e.get("order") == result.get("order"):
                    element_text = e.get("text", "")
                    break
            if not element_text:
                element_text = result.get("element_text", elements[i].get("text", "") if i < len(elements) else "")

            verdict = result.get("verdict", "not_found")
            if verdict not in ("found", "not_found", "partial"):
                verdict = "not_found"

            confidence = result.get("confidence", "low")
            if confidence not in ("high", "medium", "low"):
                confidence = "low"

            snippet = result.get("source_snippet")
            # Verify snippet is an actual substring of the prior art
            if snippet and snippet.strip() and snippet.strip() in prior_art_text:
                source_snippet = snippet.strip()
            else:
                # Snippet is hallucinated or not found — strip it
                source_snippet = None
                if verdict == "found":
                    verdict = "partial"
                    confidence = "low"

            element = ClaimComparisonElement(
                firm_id=fid,
                comparison_id=cid,
                element_text=element_text,
                sort_order=i,
                verdict=verdict,
                confidence=confidence,
                source_snippet=source_snippet,
                reasoning=result.get("reasoning"),
                argument_opportunity=result.get("argument_opportunity"),
            )
            db.add(element)

        comparison.status = "completed"
        comparison.model_used = app.tasks.settings.openrouter_text_model
        comparison.completed_at = datetime.now(UTC)
        db.commit()

    except Exception as exc:
        db.rollback()
        db.execute(_SET_FIRM_ID, {"fid": str(firm_id)})
        comparison = db.get_one(ClaimComparison, cid)
        comparison.status = "failed"
        comparison.error_message = str(exc)
        comparison.completed_at = datetime.now(UTC)
        db.commit()
        raise
    finally:
        db.close()
