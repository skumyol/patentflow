import asyncio
import json
import logging
import re
import uuid
from collections import Counter
from datetime import UTC, datetime

from sqlalchemy import or_, select

from app.core.procrastinate import procrastinate_app
from app.embeddings import embed_text
from app.models import Firm, PatentCorpus, PriorArtResult, PriorArtSearch
from app.tasks.shared import _SET_FIRM_ID

logger = logging.getLogger(__name__)


# --- Prior-art search (spec 033 / ADR-0017 + ADR-0018) ---


def _simple_keyword_extract(text: str, top_n: int = 10) -> list[str]:
    """Simple TF-based keyword extraction when AI is disabled.

    Splits by punctuation/whitespace, removes common Turkish + English
    stop words, returns top_n by frequency.
    """
    stop_words = {
        "ve", "bir", "bu", "ile", "için", "gibi", "kadar", "ancak",
        "the", "a", "an", "and", "or", "of", "to", "in", "for", "with",
        "by", "is", "are", "was", "were", "be", "been", "being",
        "have", "has", "had", "do", "does", "did", "will", "would",
        "could", "should", "may", "might", "shall", "can",
        "şu", "o", "ben", "sen", "biz", "siz", "onlar",
        "benim", "senin", "bizim", "sizin", "onların",
        "de", "da", "ki", "mi", "mı", "mu", "mü",
    }
    words = re.findall(r"[a-zA-ZçğıöşüÇĞİÖŞÜ]{3,}", text.lower())
    filtered = [w for w in words if w not in stop_words]
    return [w for w, _ in Counter(filtered).most_common(top_n)]


def _espacenet_url(publication_number: str) -> str:
    """Construct an Espacenet URL from a BigQuery publication_number."""
    return f"https://worldwide.espacenet.com/patent/search?q={publication_number}"


@procrastinate_app.task(name="app.tasks.run_prior_art_search", queue="ai_draft", retry=2)
def run_prior_art_search(search_id: str, firm_id: str) -> None:
    """Run a prior-art search in the background (spec 033).

    1. If firms.external_ai_allowed: call LLM to extract keywords/classes,
       embed query_text with BGE-M3. Else: simple keyword extraction, no
       embedding.
    2. If embedding available: pgvector cosine similarity search (top 50,
       min 0.5). Else: keyword fallback (SQL ILIKE).
    3. Store results in prior_art_results.
    4. If AI allowed: LLM novelty risk summary (Turkish).
    5. Set status='completed'. On failure: status='failed' with error.
    """
    import app.tasks

    fid = uuid.UUID(firm_id)
    sid = uuid.UUID(search_id)
    db = app.tasks._get_worker_session(fid)
    try:
        search = db.get_one(PriorArtSearch, sid)
        firm = db.get_one(Firm, fid)
        ai_allowed = firm.external_ai_allowed

        # Step 1: keyword extraction + embedding
        keywords: list[str] = []
        classes: list[str] = []
        query_embedding: list[float] | None = None

        if ai_allowed and app.tasks.settings.openrouter_api_key:
            # LLM keyword/class extraction
            try:
                prompt = (
                    "You are a patent search assistant. Extract search keywords "
                    "and suggest CPC/IPC classification codes from the following "
                    'invention disclosure. Return JSON: {"keywords": [...], '
                    '"cpc_classes": [...], "ipc_classes": [...]}.\n'
                    "Do not invent classifications not supported by the text.\n"
                    f"Disclosure: {search.query_text}"
                )
                text_output, _ = asyncio.run(app.tasks.generate(prompt))
                # Try to parse JSON from the LLM output
                try:
                    parsed = json.loads(text_output)
                    keywords = parsed.get("keywords", [])
                    classes = parsed.get("cpc_classes", []) + parsed.get("ipc_classes", [])
                except (json.JSONDecodeError, KeyError):
                    keywords = _simple_keyword_extract(search.query_text)
            except Exception as exc:
                logger.warning("LLM keyword extraction failed: %s", exc)
                keywords = _simple_keyword_extract(search.query_text)

            # BGE-M3 embedding
            try:
                query_embedding = asyncio.run(embed_text(search.query_text))
            except Exception as exc:
                logger.warning("Query embedding failed: %s", exc)
        else:
            keywords = _simple_keyword_extract(search.query_text)

        search.extracted_keywords = keywords
        search.extracted_classes = classes
        if query_embedding:
            search.query_embedding = query_embedding
        db.flush()

        # Step 2: search
        results_data: list[tuple[PatentCorpus, float]] = []

        if query_embedding:
            # pgvector cosine similarity search
            stmt = (
                select(PatentCorpus, PatentCorpus.embedding.cosine_distance(query_embedding).label("distance"))
                .order_by("distance")
                .limit(50)
            )
            rows = db.execute(stmt).all()
            for corpus_row, distance in rows:
                similarity = 1.0 - distance  # cosine distance → similarity
                if similarity >= 0.5:
                    results_data.append((corpus_row, similarity))
        else:
            # Keyword fallback: ILIKE on title/abstract
            if keywords:
                conditions = []
                for kw in keywords[:5]:  # top 5 keywords
                    conditions.append(PatentCorpus.title.ilike(f"%{kw}%"))
                    conditions.append(PatentCorpus.abstract.ilike(f"%{kw}%"))
                corpus_rows = (
                    db.query(PatentCorpus)
                    .filter(or_(*conditions))
                    .limit(50)
                    .all()
                )
                for i, cr in enumerate(corpus_rows):
                    results_data.append((cr, 1.0 - i * 0.01))  # decreasing score

        # Step 3: store results
        # Deduplicate by family_id — keep first per family
        seen_families: set[str] = set()
        rank = 0
        for corpus_row, similarity in results_data:
            fam = corpus_row.family_id or ""
            if fam and fam in seen_families:
                continue
            if fam:
                seen_families.add(fam)
            rank += 1
            result = PriorArtResult(
                firm_id=fid,
                search_id=sid,
                corpus_id=corpus_row.id,
                similarity_score=round(similarity, 4),
                title=corpus_row.title,
                abstract=corpus_row.abstract,
                applicants=corpus_row.applicants,
                inventors=corpus_row.inventors,
                ipc_classes=corpus_row.ipc_classes,
                cpc_classes=corpus_row.cpc_classes,
                filing_date=corpus_row.filing_date,
                publication_date=corpus_row.publication_date,
                priority_date=corpus_row.priority_date,
                family_id=corpus_row.family_id,
                url=_espacenet_url(corpus_row.publication_number),
                rank=rank,
            )
            db.add(result)

        search.result_count = rank

        # Step 4: novelty risk summary
        if ai_allowed and app.tasks.settings.openrouter_api_key and results_data:
            try:
                top_results = results_data[:10]
                results_text = "\n".join(
                    f"- {r[0].title} (applicant: {', '.join(r[0].applicants[:2])})"
                    for r in top_results
                )
                prompt = (
                    "You are a patent search assistant. Given the invention "
                    "disclosure and the top prior-art results below, assess the "
                    'novelty risk. Return JSON: {"risk": "low"|"moderate"|"high", '
                    '"summary": "..."}.\n'
                    "The summary must be in Turkish, max 200 words, and must NOT "
                    "state a legal conclusion.\n"
                    f"Disclosure: {search.query_text}\n"
                    f"Results:\n{results_text}"
                )
                risk_output, _ = asyncio.run(app.tasks.generate(prompt))
                try:
                    parsed = json.loads(risk_output)
                    search.novelty_risk = parsed.get("risk")
                    search.risk_summary = parsed.get("summary")
                except (json.JSONDecodeError, KeyError):
                    pass
            except Exception as exc:
                logger.warning("Novelty risk assessment failed: %s", exc)

        # Step 5: complete
        search.status = "completed"
        search.completed_at = datetime.now(UTC)
        db.commit()

    except Exception as exc:
        db.rollback()
        db.execute(_SET_FIRM_ID, {"fid": str(firm_id)})
        search = db.get_one(PriorArtSearch, sid)
        search.status = "failed"
        search.error_message = str(exc)
        search.completed_at = datetime.now(UTC)
        db.commit()
        raise
    finally:
        db.close()
