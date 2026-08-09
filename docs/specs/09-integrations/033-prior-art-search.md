# 033 — Prior-art search assistant

Status: Approved

## Problem

When preparing a patent application, the attorney must search for prior
art to assess novelty. Today this is done manually on Espacenet or
Google Patents, with no record of what was searched, what was found, or
why a result was deemed relevant or not. The firm needs a tool that:
(1) takes an invention disclosure and finds semantically similar patents
in the Turkish patent corpus, (2) presents results with enough context
to assess relevance, (3) uses an LLM to assess novelty risk, and (4)
records the search and its outcomes for audit and client reporting.

## Non-goals

- **No feature comparison table.** Element-by-element claim comparison
  is the claim comparison assistant (separate feature, spec TBD).
- **No client-ready report.** The search results are for internal use.
  A client-ready PDF report is Phase 2.
- **No guarantee of patentability.** Results are positioned as research
  assistance, not legal completeness. A disclaimer is shown.
- **No FTO (freedom-to-operate) opinion.** Out of scope.
- **No TÜRKPATENT full-text search.** The BigQuery TR corpus has
  English-translated titles + abstracts only. TR full-text (claims,
  description) would require PatSnap or a TÜRKPATENT data agreement.
- **No automated scraping of Google Patents or TÜRKPATENT portal.**
  Both carry legal risk (BotGuard, reCAPTCHA, ToS violations).
- **No EP/US corpus in MVP.** MVP corpus is TR only (~300K patents).
  EP + US can be added later by extending the BigQuery query filter.
- **No hybrid search (dense + sparse).** MVP uses dense vector similarity
  only. Hybrid search (BGE-M3 sparse + dense) requires Qdrant or
  pgvector sparse vector support — deferred.

## Interface / contract

### New Postgres extension: pgvector

```sql
CREATE EXTENSION IF NOT EXISTS vector;
```

Installed via Alembic migration. Requires Postgres superuser or RDS
superuser privilege. See ADR-0018.

### New table: `patent_corpus` (NOT tenant-scoped, no RLS)

This is a **global** table — the patent corpus is shared across all
firms, not per-tenant. It is read-only from the application's
perspective (written only by the corpus sync task).

```python
class PatentCorpus(Base):
    __tablename__ = "patent_corpus"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    publication_number: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    # BigQuery publication_number (e.g. "TR-2018-00001-A")
    country: Mapped[str] = mapped_column(String(10), nullable=False)
    # Always "TR" for MVP corpus.
    doc_number: Mapped[str] = mapped_column(String(50), nullable=False)
    kind: Mapped[str | None] = mapped_column(String(10))
    title: Mapped[str] = mapped_column(Text, nullable=False)
    # English-translated title from BigQuery.
    title_localized: Mapped[str | None] = mapped_column(Text)
    # Original-language title if available (not in BigQuery for TR —
    # populated only if a future data source provides it).
    abstract: Mapped[str | None] = mapped_column(Text)
    # English-translated abstract from BigQuery.
    applicants: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, server_default="{}"
    )
    inventors: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, server_default="{}"
    )
    ipc_classes: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, server_default="{}"
    )
    cpc_classes: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, server_default="{}"
    )
    filing_date: Mapped[date | None] = mapped_column(Date)
    publication_date: Mapped[date | None] = mapped_column(Date)
    priority_date: Mapped[date | None] = mapped_column(Date)
    family_id: Mapped[str | None] = mapped_column(String(50))
    embedding: Mapped[Any] = mapped_column(Vector(1024), nullable=False)
    # BGE-M3 embedding of title + " " + abstract (1024 dimensions).
    embedded_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # When the embedding was generated. Null = not yet embedded.
    corpus_synced_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    # When the bibliographic data was last synced from BigQuery.
```

HNSW index on the `embedding` column for fast approximate nearest
neighbor search:

```sql
CREATE INDEX patent_corpus_embedding_idx ON patent_corpus
    USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64);
```

### New table: `prior_art_searches` (tenant-scoped, RLS)

```python
class PriorArtSearch(Base):
    __tablename__ = "prior_art_searches"

    id: Mapped[uuid.UUID] = _uuid_pk()
    firm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("firms.id"), nullable=False
    )
    file_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("patent_files.id", ondelete="SET NULL"),
        nullable=True,
    )
    # Optional link to a matter. Searches can be standalone too.
    query_text: Mapped[str] = mapped_column(Text, nullable=False)
    # The invention disclosure text entered by the user.
    query_embedding: Mapped[list[float] | None] = mapped_column(
        Vector(1024), nullable=True
    )
    # BGE-M3 embedding of the query_text. Null if AI/embedding disabled.
    extracted_keywords: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, server_default="{}"
    )
    # LLM-extracted search keywords (for display + audit).
    extracted_classes: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, server_default="{}"
    )
    # LLM-suggested CPC/IPC classes (for display + audit).
    status: Mapped[str] = mapped_column(
        String(20), default="pending", server_default="pending"
    )
    # pending | completed | failed
    result_count: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0"
    )
    novelty_risk: Mapped[str | None] = mapped_column(String(20))
    # LLM assessment: "low" | "moderate" | "high" | None (if AI disabled)
    risk_summary: Mapped[str | None] = mapped_column(Text)
    # LLM-generated novelty risk summary (Turkish).
    error_message: Mapped[str | None] = mapped_column(Text)
    # Populated when status='failed'.
    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
```

### New table: `prior_art_results` (tenant-scoped, RLS)

```python
class PriorArtResult(Base):
    __tablename__ = "prior_art_results"

    id: Mapped[uuid.UUID] = _uuid_pk()
    firm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("firms.id"), nullable=False
    )
    search_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("prior_art_searches.id", ondelete="CASCADE"),
        nullable=False,
    )
    corpus_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("patent_corpus.id"), nullable=False
    )
    # FK to patent_corpus (global table, not RLS-scoped).
    similarity_score: Mapped[float] = mapped_column(Float, nullable=False)
    # Cosine similarity (0-1, higher = more similar).
    title: Mapped[str] = mapped_column(Text, nullable=False)
    # Denormalized from patent_corpus for display without a join.
    abstract: Mapped[str | None] = mapped_column(Text)
    applicants: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, server_default="{}"
    )
    inventors: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, server_default="{}"
    )
    ipc_classes: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, server_default="{}"
    )
    cpc_classes: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, server_default="{}"
    )
    filing_date: Mapped[date | None] = mapped_column(Date)
    publication_date: Mapped[date | None] = mapped_column(Date)
    priority_date: Mapped[date | None] = mapped_column(Date)
    family_id: Mapped[str | None] = mapped_column(String(50))
    url: Mapped[str] = mapped_column(Text, nullable=False)
    # Link to Espacenet full record (constructed from publication_number).
    rank: Mapped[int] = mapped_column(Integer, nullable=False)
    # Result rank (1 = most similar).
    reviewed: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false"
    )
    relevant: Mapped[bool | None] = mapped_column(Boolean)
    # User's assessment: True=relevant, False=not relevant, None=not yet reviewed.
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
```

### API endpoints (staff-only)

#### `POST /api/prior-art/searches` — submit a search (async)

```python
class PriorArtSearchCreate(BaseModel):
    query_text: str
    # Invention disclosure text (min 50 chars).
    file_id: uuid.UUID | None = None
    # Optional link to a matter.

@router.post("/api/prior-art/searches", response_model=PriorArtSearchOut,
             status_code=201)
def create_search(body, current_user, db):
    """Creates a prior_art_searches row with status='pending', then
    enqueues a procrastinate task (ADR-0002) to run the search.
    Returns immediately with the pending search.

    The background task:
    1. If firms.external_ai_allowed: call LLM to extract keywords and
       CPC/IPC classes from query_text. If AI is disabled, use simple
       keyword extraction (split by punctuation, take top-N by TF).
    2. If firms.external_ai_allowed: embed query_text with BGE-M3 via
       OpenRouter embeddings API. Store as query_embedding.
       If AI is disabled: skip embedding, search by keyword fallback
       (SQL ILIKE on patent_corpus title/abstract).
    3. If query_embedding is set: pgvector similarity search
       (cosine distance, top 50, min similarity 0.5).
       Else: keyword fallback search (ILIKE, top 50).
    4. Store results in prior_art_results with denormalized bibliographic
       data + similarity_score + rank.
    5. If firms.external_ai_allowed: call LLM to generate a novelty risk
       summary (Turkish) from the top 10 results.
       If AI is disabled: novelty_risk=None.
    6. Set status='completed', completed_at=now.
    On failure (embedding API error, pgvector error): set
       status='failed', error_message.
    Records a 'prior_art.search' audit event.

    The endpoint records a 'prior_art.search.create' audit event.
    """
```

#### `GET /api/prior-art/searches` — list searches

```python
@router.get("/api/prior-art/searches", response_model=list[PriorArtSearchSummary])
def list_searches(
    file_id: uuid.UUID | None = Query(None),
    current_user: CurrentUser = Depends(require_staff),
    db: Session = Depends(get_db),
):
    """List searches for the firm, optionally filtered by file_id.
    Sorted by created_at descending. Returns summary (no results)."""
```

#### `GET /api/prior-art/searches/{id}` — get search with results

```python
@router.get("/api/prior-art/searches/{search_id}", response_model=PriorArtSearchOut)
def get_search(search_id, current_user, db):
    """Returns the search with all results, sorted by rank.
    Used by the frontend to poll for completion (status pending → completed)."""
```

#### `PATCH /api/prior-art/results/{id}` — mark result relevance

```python
class PriorArtResultUpdate(BaseModel):
    relevant: bool | None = None
    notes: str | None = None

@router.patch("/api/prior-art/results/{result_id}", response_model=PriorArtResultOut)
def update_result(result_id, body, current_user, db):
    """Update a result's relevance assessment and notes.
    Sets reviewed=True. Records a 'prior_art.result.review' audit event."""
```

### Corpus sync task (background, admin-triggered)

```python
# app/tasks.py

@task(name="prior_art.sync_corpus")
def sync_patent_corpus():
    """Sync the TR patent corpus from Google BigQuery.

    1. Query BigQuery: SELECT publication_number, country_code, title,
       abstract_localized, applicant_harmonized, inventor_harmonized,
       ipc, cpc, filing_date, publication_date, priority_date, family_id
       FROM `patents-public-data.patents.publications`
       WHERE country_code = 'TR'
       AND publication_date >= [last_sync_date or '2000-01-01']

    2. Upsert into patent_corpus (ON CONFLICT publication_number UPDATE).

    3. For new/updated rows without embedding or with stale embedded_at:
       batch embed title + abstract with BGE-M3 via OpenRouter
       (batch size 100, throttle 1 req/sec to respect rate limits).
       Update embedding + embedded_at.

    4. Log sync stats (rows fetched, rows upserted, rows embedded).

    Triggered by:
    - Initial load: manual admin command (CLI or admin endpoint).
    - Weekly: procrastinate periodic task (every Sunday 02:00 UTC).
    """
```

### BigQuery client

```python
# app/bigquery.py

from google.cloud import bigquery

class PatentBigQueryClient:
    """Google BigQuery client for patent corpus extraction (ADR-0017).
    Uses the public dataset patents-public-data.patents.publications.
    Auth via GOOGLE_APPLICATION_CREDENTIALS env var (service account JSON)."""

    def __init__(self):
        self.client = bigquery.Client()

    def fetch_tr_patents(
        self, since: date | None = None, limit: int | None = None
    ) -> Iterator[dict]:
        """Fetch TR patents from BigQuery, optionally since a date.
        Yields dicts with publication_number, title, abstract, etc.
        """
        query = """
            SELECT
                publication_number,
                country_code,
                title,
                abstract_localized,
                applicant_harmonized,
                inventor_harmonized,
                ipc,
                cpc,
                filing_date,
                publication_date,
                priority_date,
                family_id
            FROM `patents-public-data.patents.publications`
            WHERE country_code = 'TR'
        """
        if since:
            query += f" AND publication_date >= '{since.isoformat()}'"
        if limit:
            query += f" LIMIT {limit}"
        return self.client.query(query).result()
```

### Embedding client

```python
# app/embeddings.py

class EmbeddingClient:
    """BGE-M3 embedding client via OpenRouter (ADR-0018).
    Uses POST /api/v1/embeddings with model baai/bge-m3.
    Returns 1024-dimensional vectors."""

    def __init__(self, api_key: str, base_url: str):
        ...

    async def embed(self, text: str) -> list[float]:
        """Embed a single text. Returns 1024-dim vector."""
        ...

    async def embed_batch(self, texts: list[str]) -> list[list[float]]:
        """Embed multiple texts. Batch size limited by OpenRouter.
        Throttle to 1 req/sec for bulk operations."""
        ...
```

### LLM integration

Keyword extraction and novelty risk assessment use the existing
OpenRouter chat completions client (ADR-006), gated by
`firms.external_ai_allowed`. When AI is disabled:
- Keywords: simple TF extraction (split text, remove stop words, take
  top 10 by frequency).
- Classes: empty (no LLM to suggest CPC/IPC).
- Embedding: skipped (keyword fallback search via SQL ILIKE).
- Novelty risk: None (no LLM assessment).

The LLM prompt for keyword extraction:
```
You are a patent search assistant. Extract search keywords and suggest
CPC/IPC classification codes from the following invention disclosure.
Return JSON: {"keywords": [...], "cpc_classes": [...], "ipc_classes": [...]}.
Do not invent classifications not supported by the text.
Disclosure: {query_text}
```

The LLM prompt for novelty risk:
```
You are a patent search assistant. Given the invention disclosure and
the top prior-art results below, assess the novelty risk.
Return JSON: {"risk": "low"|"moderate"|"high", "summary": "..."}.
The summary must be in Turkish, max 200 words, and must NOT state a
legal conclusion. Use hedged language: "benzer başvurular mevcut",
"kısıtlı farklılık", etc.
Disclosure: {query_text}
Results: {top_10_results}
```

### Frontend

- **File detail page**: a "Önceki teknik araştırması" section showing
  past searches for the file. A "Yeni araştırma" button opens a textarea
  for the invention disclosure text and submits the search.
- **Search results page** (`/prior-art/{search_id}`): polls the search
  endpoint while status='pending' (every 3s). When completed, shows:
  - Search query text
  - Extracted keywords/classes
  - Novelty risk badge (low=green, moderate=amber, high=red)
  - Risk summary (Turkish)
  - Results table with:
    - Title (with Espacenet link)
    - Similarity score (percentage)
    - Applicant, filing date, publication date
    - IPC/CPC classes
    - Abstract (collapsible)
    - Relevance toggle (relevant / not relevant / unreviewed)
    - Notes field
  - Disclaimer: "Bu sonuçlar araştırma yardımıdır, hukuki tamlık
    garantisi vermez. PatentFlow EPATS'ta işlem yapmaz."
- **Admin: corpus sync** — a settings page section showing corpus stats
  (total patents, last sync date, embedded count) and a "Senkronize et"
  button to trigger a manual sync. The weekly auto-sync runs without UI.

## Acceptance criteria

- [ ] `pgvector` extension is installed via Alembic migration.
- [ ] `patent_corpus` table exists with an HNSW index on the embedding
  column.
- [ ] `prior_art_searches` and `prior_art_results` tables exist,
  tenant-scoped with RLS policies.
- [ ] `POST /api/prior-art/searches` creates a search with
  status='pending' and enqueues a background task. Returns 201
  immediately.
- [ ] The background task, when `external_ai_allowed=True`: embeds the
  query with BGE-M3, runs pgvector similarity search, stores results,
  generates novelty risk summary, sets status='completed'.
- [ ] The background task, when `external_ai_allowed=False`: uses
  keyword fallback (SQL ILIKE), stores results, sets
  status='completed' with novelty_risk=None.
- [ ] The background task, on failure (embedding API error, BigQuery
  error, pgvector error): sets status='failed' with error_message.
- [ ] `GET /api/prior-art/searches` returns searches sorted by
  `created_at` descending, optionally filtered by `file_id`.
- [ ] `GET /api/prior-art/searches/{id}` returns the search with all
  results sorted by `rank`. Status field reflects pending/completed/failed.
- [ ] `PATCH /api/prior-art/results/{id}` sets `relevant` and `notes`,
  sets `reviewed=True`, and creates an audit event.
- [ ] All endpoints are staff-only (JWT auth, `require_staff`).
- [ ] `prior_art_searches` and `prior_art_results` are tenant-scoped
  with RLS. Cross-firm access returns 404.
- [ ] `patent_corpus` is NOT tenant-scoped (global, shared across firms).
  It is read-only from the API — no endpoint writes to it directly.
- [ ] The corpus sync task fetches TR patents from BigQuery and upserts
  into `patent_corpus`, embedding new/updated rows with BGE-M3.
- [ ] The corpus sync task is triggered manually (admin endpoint) and
  automatically (weekly periodic task).
- [ ] The file detail page shows a "Önceki teknik araştırması" section
  with past searches and a "Yeni araştırma" button.
- [ ] The search results page polls while pending, then displays results
  with similarity scores, Espacenet links, relevance toggles, and a
  disclaimer.
- [ ] The disclaimer text "Bu sonuçlar araştırma yardımıdır, hukuki
  tamlık garantisi vermez" is visible on the results page.
- [ ] Invalid `query_text` (less than 50 chars) returns 422.
- [ ] When `OPENROUTER_API_KEY` is not configured, the search fails with
  a clear error message ("AI yapılandırılmamış — anahtar kelime
  araması kullanıldı" when AI disabled, or error when AI enabled but
  key missing).
- [ ] When `GOOGLE_APPLICATION_CREDENTIALS` is not configured, the
  corpus sync task fails with a clear error message.

## Test plan

`tests/integration/test_prior_art_search.py`:
- `test_create_search_with_ai` — firm with `external_ai_allowed=True`,
  mock OpenRouter embeddings + LLM, seed patent_corpus with 10 rows,
  verify search completes with similarity scores, results, novelty risk.
- `test_create_search_without_ai` — firm with `external_ai_allowed=False`,
  seed patent_corpus, verify search completes with keyword fallback
  (ILIKE), no embedding, `novelty_risk=None`.
- `test_create_search_async_returns_pending` — POST returns 201 with
  status='pending' immediately, background task runs separately.
- `test_create_search_short_query_422` — query_text < 50 chars returns 422.
- `test_list_searches_by_file` — seed 3 searches for a file, verify list.
- `test_get_search_with_results` — seed a completed search with 5 results,
  verify results sorted by rank with similarity scores.
- `test_update_result_sets_reviewed` — PATCH a result, verify
  reviewed=True, relevant set, audit event created.
- `test_rls_isolation` — Firm A's searches are not visible to Firm B.
- `test_non_staff_cannot_access` — client token gets 403.
- `test_patent_corpus_not_rls_scoped` — verify patent_corpus is
  accessible from any firm's session (global table).

`tests/unit/test_corpus_sync.py`:
- `test_sync_fetches_tr_patents` — mock BigQuery client, verify
  patent_corpus rows are upserted.
- `test_sync_embeds_new_rows` — mock OpenRouter embeddings, verify
  embedding + embedded_at are set.
- `test_sync_skips_already_embedded` — rows with embedded_at are not
  re-embedded.
- `test_sync_handles_bigquery_error` — mock BigQuery raising error,
  verify task fails gracefully.

All external calls (BigQuery, OpenRouter) must be mocked — no real
external calls in the test suite.

## New dependencies / infra

- **Google BigQuery** — [ADR-0017](../../adr/0017-epo-ops-patent-data-source.md)
  (Proposed). Free 1 TB/month. Auth via `GOOGLE_APPLICATION_CREDENTIALS`
  env var (GCP service account JSON key).
  New Python dependency: `google-cloud-bigquery` (PyPI).
- **pgvector** — [ADR-0018](../../adr/0018-pgvector-bge-m3-semantic-search.md)
  (Proposed). Postgres extension (`CREATE EXTENSION vector`).
  New Python dependency: `pgvector` (PyPI, SQLAlchemy/ORM integration).
- **BGE-M3 via OpenRouter** — ADR-0018. Uses existing OpenRouter API
  key (ADR-0006). No new credential. Endpoint: `POST /api/v1/embeddings`
  with `model: baai/bge-m3`.
- **No new task queue** — uses existing procrastinate (ADR-0002).

## Open questions

- Should the corpus sync be admin-only or available to all staff? MVP:
  admin-only (firm admin role). The weekly auto-sync runs without UI.
- Should results be deduplicated by family ID? MVP: yes — show only the
  first publication per family, with a "family members" link to
  Espacenet.
- Should the novelty risk summary require approval before being shown?
  MVP: no — shown immediately with a disclaimer, consistent with how AI
  draft previews work (ADR-002 applies to export, not in-app display).
- What is the minimum similarity score for results? MVP: 0.5 (cosine).
  Results below 0.5 are excluded as likely irrelevant.
- Should the search support filtering by IPC/CPC class? MVP: no — the
  semantic search handles relevance. Class filtering is a follow-up.
- What happens if the corpus is empty (initial sync not yet run)? The
  search completes with 0 results and a message: "Patent corpus henüz
  yüklenmemiş. Yöneticinizle iletişime geçin."
- Should the BigQuery query also fetch TR patents with Turkish-language
  titles? BigQuery has `title_localized` for some countries but TR
  titles may only be in English translation. MVP: use English title;
  Turkish title is populated only if a future data source provides it.
