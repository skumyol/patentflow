# 0018 — pgvector + BGE-M3 via OpenRouter for semantic patent search

Status: Accepted

## Context

The prior-art search assistant (spec 033) uses semantic similarity
search to find relevant patents given an invention disclosure. This
requires: (1) a vector store to hold patent embeddings, and (2) an
embedding model that supports Turkish + English (the user's query may
be in Turkish, the BigQuery corpus has English-translated titles/
abstracts).

The research doc
(`docs/research/2026-08-prior-art-search-research.md`, §7) evaluated
vector stores and embedding models:

**Vector stores:**
- **pgvector** — Postgres extension, HNSW/IVFFlat indexing, no new
  infrastructure component. PatentFlow already uses Postgres (ADR-0004).
  Sufficient for tens of millions of vectors.
- **Qdrant** — purpose-built vector database, used by &AI for 250B+
  tokens. Better for production scale (100M+ vectors) and hybrid search
  (dense + sparse). Adds a new infrastructure component.

**Embedding models (multilingual, Turkish support):**
- **BGE-M3** (`baai/bge-m3`) — 100+ languages including Turkish, 8192
  token context, 1024 dimensions. Dense + sparse + multi-vector. SOTA
  multilingual. Available on OpenRouter at $0.00000001/token.
- **multilingual-e5-large** — 100 languages, 512 token context, 1024
  dimensions. Shorter context than BGE-M3.
- **turkish-e5-large** — Turkish-finetuned from mE5, 512 token context.
  Best for Turkish-only retrieval but shorter context.

**Cost estimate for TR corpus (~300K patents):**
- Average title + abstract: ~270 tokens
- 300K × 270 × $0.00000001 = **$0.81** (one-time initial embedding)
- Weekly update (~500 new patents): 500 × 270 × $0.00000001 = **$0.001/week**
- Per search query: ~500 tokens × $0.00000001 = **$0.000005/query**

## Decision

Use **pgvector** as the vector store and **BGE-M3** (`baai/bge-m3`) via
OpenRouter's embeddings API (`POST /api/v1/embeddings`) as the embedding
model.

- pgvector avoids a new infrastructure component — it's a Postgres
  extension on the existing database.
- BGE-M3 is available through the existing OpenRouter API key
  (ADR-0006), no new credential or provider relationship.
- 1024-dimensional vectors × 300K patents ≈ 1.2 GB storage — well within
  Postgres capacity.
- HNSW indexing provides sub-second similarity search at this scale.

## Alternatives considered

- **Qdrant.** Rejected for MVP — adds a new infrastructure component
  (separate service, monitoring, backup). pgvector is sufficient for
  300K vectors. Migrate to Qdrant if/when corpus exceeds ~10M vectors
  or hybrid search (dense + sparse) becomes needed.
- **multilingual-e5-large.** Rejected — 512 token context is too short
  for patent abstracts (some exceed 512 tokens). BGE-M3's 8192 context
  handles full abstracts without truncation.
- **turkish-e5-large.** Rejected — also 512 token context, and
  Turkish-only. The BigQuery TR corpus has English-translated text, so
  a multilingual model that handles both Turkish (user query) and
  English (corpus) is needed. BGE-M3 does both.
- **Self-hosted BGE-M3.** Rejected for MVP — running a 568M parameter
  model requires GPU compute on the VPS. OpenRouter's hosted endpoint
  is cheaper ($0.81 one-time vs GPU instance cost) and requires no
  local infrastructure. Can revisit if embedding volume becomes high
  enough to justify self-hosting.
- **Voyage AI / Cohere embeddings.** Rejected — would add a new
  provider relationship and credential. OpenRouter already provides
  BGE-M3 access through the existing API key.

## Consequences

Positive:
- No new infrastructure — pgvector is a Postgres extension, BGE-M3 is
  accessed via the existing OpenRouter API key.
- Sub-second semantic search at 300K vectors with HNSW indexing.
- Cross-lingual retrieval — Turkish query matches English-translated
  TR patent corpus.
- Extremely low embedding cost (~$1 for initial corpus, ~$0.001/week
  for updates).
- 8192 token context — no truncation of patent abstracts.

Negative:
- pgvector HNSW index adds memory overhead (~1.5x vector size for the
  graph structure — ~1.8 GB for 300K × 1024-dim vectors).
- OpenRouter embeddings API is a new usage pattern — existing code only
  uses OpenRouter for chat completions. A small client addition is
  needed (`POST /api/v1/embeddings`).
- BGE-M3 on OpenRouter is a shared endpoint — rate limits may apply for
  bulk embedding (300K docs). May need to batch with throttling.
- pgvector extension must be installed on the Postgres server —
  requires `CREATE EXTENSION vector` (superuser or RDS superuser).

## Revisit trigger

- When corpus exceeds ~10M vectors (migrate to Qdrant for performance).
- When OpenRouter embedding rate limits block bulk corpus building
  (consider self-hosted BGE-M3 or a dedicated embedding provider).
- When hybrid search (dense + sparse + ColBERT) is needed for better
  recall (would require Qdrant or pgvector sparse vector support).
- When per-query embedding latency on OpenRouter exceeds 2s (consider
  self-hosted model for query-time embeddings).
