# 0017 — Google BigQuery as patent corpus source for prior-art search

Status: Accepted

## Context

The prior-art search assistant (spec 033, Phase 6) needs a patent data
source to build a searchable corpus of Turkish patents. The research doc
(`docs/research/2026-08-prior-art-search-research.md`) evaluated 10+
APIs. The initial proposal was to use EPO OPS for live keyword queries,
but the decision was revised to use **Google BigQuery** for bulk corpus
building + **pgvector** for semantic search, which provides better
relevance than keyword matching and avoids per-query API rate limits.

Key findings from the research:

- **Google BigQuery** public dataset
  (`patents-public-data.patents.publications`, 166M+ publications, CC BY
  4.0) includes TR patents (filtered by `country_code = 'TR'`,
  ~300K publications). TR coverage is bibliographic only: title +
  abstract (English translations), applicant, inventor, IPC/CPC
  classifications, filing/publication/priority dates, family ID. No TR
  full-text (claims/description) in BigQuery.
- **Free tier:** 1 TB/month query quota — more than sufficient for
  a one-time TR corpus extraction (~few GB) and weekly incremental
  updates (~MBs).
- **EPO OPS** was the initial proposal (free, REST, 80+ countries) but
  is a live query API with ~10 searches/min rate limit — not suitable
  for building a local embedded corpus for semantic search.
- **TÜRKPATENT** has no official API. The portal's internal endpoint is
  reCAPTCHA-protected; reverse-engineering it violates ToS (§11) and
  carries TCK 243/244 risk.
- **PatSnap Open Platform** is the most accessible commercial option but
  credit-based pricing is unpredictable for a SaaS product.

## Decision

Use **Google BigQuery** public dataset
(`patents-public-data.patents.publications`) as the patent corpus
source. Build a local corpus of TR patents (~300K) by querying BigQuery
for bibliographic data, then embed titles + abstracts with BGE-M3 (via
OpenRouter, ADR-0018) and store vectors in pgvector for semantic search.

Corpus scope: **TR only** for MVP (~300K publications). EP + US can be
added later by extending the BigQuery query filter.

Corpus updates: **initial bulk load + weekly incremental** via a
procrastinate background task (ADR-0002) that queries BigQuery for TR
patents published since the last sync.

## Alternatives considered

- **EPO OPS (live queries).** Rejected — rate-limited (~10/min), not
  suitable for semantic search which requires a pre-built local corpus.
  Can be added as a supplementary live-lookup source for individual
  patent details (legal status, family) if needed.
- **PatSnap Open Platform.** Rejected — credit-based pricing is
  unpredictable, free starter tier is evaluation-only (10K credits, 90
  days). Can be added later for TR full-text if needed.
- **TÜRKPATENT portal (reverse-engineered).** Rejected — undocumented,
  reCAPTCHA-protected, ToS violation risk (§11), TCK 243/244 cybercrime
  exposure.
- **EPO bulk data sets (weekly downloads).** Deferred — suitable for
  EP patent corpus building but more complex than BigQuery SQL queries.
  BigQuery is simpler for the TR-only MVP scope.

## Consequences

Positive:
- Free 1 TB/month — TR corpus extraction + weekly updates use a tiny
  fraction of the quota.
- SQL interface — straightforward to filter by country, date range,
  classification.
- CC BY 4.0 license — no restrictions on building a search index from
  the data.
- English-translated titles/abstracts — BGE-M3 handles cross-lingual
  similarity (Turkish query → English corpus), so the user can search
  in Turkish and match against English-translated TR patents.
- No per-query API rate limits — semantic search runs locally against
  pgvector.

Negative:
- No TR full-text — only title + abstract (English translations). No
  Turkish-language claims or description in BigQuery. Full-text would
  require PatSnap or a TÜRKPATENT data agreement.
- GCP service account required — adds a credential to manage
  (`GOOGLE_APPLICATION_CREDENTIALS` or a service account JSON key).
- Corpus can go stale between weekly updates — very recent patents
  (published in the last week) won't be in the search index until the
  next sync.
- BigQuery dataset schema can change — Google updates the
  `patents-public-data` dataset periodically. The query must be
  version-pinned or tested against the current schema.

## Revisit trigger

- When TR full-text coverage becomes a customer requirement (would
  require PatSnap or a TÜRKPATENT data agreement).
- When the corpus is expanded beyond TR (EP + US would increase the
  BigQuery query volume and embedding cost — re-evaluate at that point).
- When BigQuery free quota is consistently exceeded (would require
  BigQuery billing enabled — a cost decision).
