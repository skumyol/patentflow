"""add prior-art search tables + pgvector extension (spec 033)

Revision ID: e2b7c9d4f6a8
Revises: d1a6b8c3e5f7
Create Date: 2026-08-09

Prior-art search assistant (spec 033). Three new tables:
- patent_corpus: global (NOT tenant-scoped) TR patent corpus with BGE-M3
  embeddings stored in pgvector. Written by the corpus sync task only.
- prior_art_searches: tenant-scoped search records with RLS.
- prior_art_results: tenant-scoped search results with RLS.

Requires the pgvector extension (ADR-0018). The extension must be
installed on the Postgres server first (apt install postgresql-18-pgvector
or equivalent).
"""
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

from alembic import op

revision = "e2b7c9d4f6a8"
down_revision = "d1a6b8c3e5f7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # pgvector extension (ADR-0018). Must be installed on the server first.
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    # --- patent_corpus: global table, NOT tenant-scoped, no RLS ---
    op.create_table(
        "patent_corpus",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("publication_number", sa.String(50), unique=True, nullable=False),
        sa.Column("country", sa.String(10), nullable=False),
        sa.Column("doc_number", sa.String(50), nullable=False),
        sa.Column("kind", sa.String(10), nullable=True),
        sa.Column("title", sa.Text, nullable=False),
        sa.Column("title_localized", sa.Text, nullable=True),
        sa.Column("abstract", sa.Text, nullable=True),
        sa.Column("applicants", sa.dialects.postgresql.JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("inventors", sa.dialects.postgresql.JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("ipc_classes", sa.dialects.postgresql.JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("cpc_classes", sa.dialects.postgresql.JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("filing_date", sa.Date, nullable=True),
        sa.Column("publication_date", sa.Date, nullable=True),
        sa.Column("priority_date", sa.Date, nullable=True),
        sa.Column("family_id", sa.String(50), nullable=True),
        # embedding column: 1024-dim BGE-M3 vector. Using raw SQL since
        # Alembic autodetect doesn't know about pgvector types.
        sa.Column("embedding", sa.dialects.postgresql.ARRAY(sa.Float), nullable=True),
        sa.Column("embedded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("corpus_synced_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    # Convert the embedding column to a proper vector type
    op.execute("ALTER TABLE patent_corpus ALTER COLUMN embedding TYPE vector(1024) USING embedding::vector(1024)")
    op.execute("ALTER TABLE patent_corpus ALTER COLUMN embedding SET NOT NULL")

    # HNSW index for fast cosine similarity search
    op.execute(
        "CREATE INDEX patent_corpus_embedding_idx ON patent_corpus "
        "USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64)"
    )
    op.create_index("patent_corpus_country_idx", "patent_corpus", ["country"])
    op.create_index("patent_corpus_publication_date_idx", "patent_corpus", ["publication_date"])

    # --- prior_art_searches: tenant-scoped, RLS ---
    op.create_table(
        "prior_art_searches",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("firm_id", UUID(as_uuid=True), sa.ForeignKey("firms.id"), nullable=False),
        sa.Column("file_id", UUID(as_uuid=True), sa.ForeignKey("patent_files.id", ondelete="SET NULL"), nullable=True),
        sa.Column("query_text", sa.Text, nullable=False),
        sa.Column("query_embedding", sa.dialects.postgresql.ARRAY(sa.Float), nullable=True),
        sa.Column("extracted_keywords", sa.dialects.postgresql.JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("extracted_classes", sa.dialects.postgresql.JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("result_count", sa.Integer, nullable=False, server_default="0"),
        sa.Column("novelty_risk", sa.String(20), nullable=True),
        sa.Column("risk_summary", sa.Text, nullable=True),
        sa.Column("error_message", sa.Text, nullable=True),
        sa.Column("created_by", UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.execute("ALTER TABLE prior_art_searches ALTER COLUMN query_embedding TYPE vector(1024) USING query_embedding::vector(1024)")

    # --- prior_art_results: tenant-scoped, RLS ---
    op.create_table(
        "prior_art_results",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("firm_id", UUID(as_uuid=True), sa.ForeignKey("firms.id"), nullable=False),
        sa.Column("search_id", UUID(as_uuid=True), sa.ForeignKey("prior_art_searches.id", ondelete="CASCADE"), nullable=False),
        sa.Column("corpus_id", sa.Integer, sa.ForeignKey("patent_corpus.id"), nullable=False),
        sa.Column("similarity_score", sa.Float, nullable=False),
        sa.Column("title", sa.Text, nullable=False),
        sa.Column("abstract", sa.Text, nullable=True),
        sa.Column("applicants", sa.dialects.postgresql.JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("inventors", sa.dialects.postgresql.JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("ipc_classes", sa.dialects.postgresql.JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("cpc_classes", sa.dialects.postgresql.JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("filing_date", sa.Date, nullable=True),
        sa.Column("publication_date", sa.Date, nullable=True),
        sa.Column("priority_date", sa.Date, nullable=True),
        sa.Column("family_id", sa.String(50), nullable=True),
        sa.Column("url", sa.Text, nullable=False),
        sa.Column("rank", sa.Integer, nullable=False),
        sa.Column("reviewed", sa.Boolean, nullable=False, server_default=sa.text("false")),
        sa.Column("relevant", sa.Boolean, nullable=True),
        sa.Column("notes", sa.Text, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    # RLS for tenant-scoped tables (ADR-0004)
    for table in ("prior_art_searches", "prior_art_results"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY {table}_isolation ON {table} "
            f"USING (firm_id = current_setting('app.firm_id')::uuid) "
            f"WITH CHECK (firm_id = current_setting('app.firm_id')::uuid)"
        )
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")

    # FK indexes for query performance
    op.create_index("prior_art_searches_firm_id_idx", "prior_art_searches", ["firm_id"])
    op.create_index("prior_art_searches_file_id_idx", "prior_art_searches", ["file_id"])
    op.create_index("prior_art_results_search_id_idx", "prior_art_results", ["search_id"])
    op.create_index("prior_art_results_firm_id_idx", "prior_art_results", ["firm_id"])


def downgrade() -> None:
    for table in ("prior_art_results", "prior_art_searches"):
        op.execute(f"DROP POLICY IF EXISTS {table}_isolation ON {table}")
    op.drop_table("prior_art_results")
    op.drop_table("prior_art_searches")
    op.execute("DROP INDEX IF EXISTS patent_corpus_embedding_idx")
    op.drop_table("patent_corpus")
    # Do NOT drop the vector extension — other things may depend on it.
