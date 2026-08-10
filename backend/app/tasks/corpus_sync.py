import asyncio
import logging
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.bigquery import PatentBigQueryClient
from app.core.database import engine
from app.core.procrastinate import procrastinate_app
from app.embeddings import embed_batch
from app.models import PatentCorpus

logger = logging.getLogger(__name__)


@procrastinate_app.task(name="app.tasks.sync_patent_corpus", queue="ai_draft", retry=0)
def sync_patent_corpus(limit: int | None = None) -> None:
    """Sync the TR patent corpus from Google BigQuery (ADR-0017).

    1. Fetch TR patents from BigQuery (optionally limited by `limit` for
       testing/initial partial loads).
    2. Upsert into patent_corpus (ON CONFLICT publication_number UPDATE).
    3. For new/updated rows without embedding: batch embed with BGE-M3.

    Uses a non-RLS session (patent_corpus is global, not tenant-scoped).
    """
    db = Session(engine)  # no RLS — global table
    try:
        client = PatentBigQueryClient()
        rows = client.fetch_patents(limit=limit)
        logger.info("BigQuery returned %d TR patents", len(rows))

        # Find which rows need embedding
        to_embed: list[tuple[int, str]] = []
        now = datetime.now(UTC)

        for row_data in rows:
            pub_num = row_data["publication_number"]
            existing = (
                db.query(PatentCorpus)
                .filter(PatentCorpus.publication_number == pub_num)
                .first()
            )
            text_to_embed = (row_data["title"] or "") + " " + (row_data["abstract"] or "")
            text_to_embed = text_to_embed.strip()

            if existing:
                # Update bibliographic data
                for key, val in row_data.items():
                    setattr(existing, key, val)
                existing.corpus_synced_at = now
                if not existing.embedded_at and text_to_embed:
                    to_embed.append((existing.id, text_to_embed))
            else:
                # Insert new — embedding will be set after
                corpus_row = PatentCorpus(
                    embedding=[0.0] * 1024,  # placeholder, replaced after embedding
                    **row_data,
                )
                corpus_row.corpus_synced_at = now
                db.add(corpus_row)
                db.flush()
                if text_to_embed:
                    to_embed.append((corpus_row.id, text_to_embed))

        db.commit()
        logger.info("Upserted %d corpus rows, %d need embedding", len(rows), len(to_embed))

        # Batch embed
        if to_embed:
            ids = [r[0] for r in to_embed]
            texts = [r[1] for r in to_embed]
            embeddings = asyncio.run(embed_batch(texts))

            for row_id, embedding in zip(ids, embeddings, strict=True):
                db.query(PatentCorpus).filter(PatentCorpus.id == row_id).update(
                    {"embedding": embedding, "embedded_at": now}
                )
            db.commit()
            logger.info("Embedded %d corpus rows", len(to_embed))

    except Exception:
        db.rollback()
        logger.exception("Corpus sync failed")
        raise
    finally:
        db.close()
