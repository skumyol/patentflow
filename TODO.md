# Master TODO

## Immediate

- [x] Confirm product name and working brand. — PatentFlow TR (spec 008)
- [ ] Ask client for 5 anonymized patent files.
- [ ] Ask client for 3 official TÜRKPATENT letters.
- [ ] Ask client for 3 petitions/objections/defence samples.
- [ ] Ask client for Marksoft export sample.
- [x] Ask client whether system should be cloud or private server. — VPS (ADR-0003)
- [x] Confirm Turkish, English, or bilingual UI. — Turkish (specs 006–008)
- [ ] Confirm if focus is patent only or patent + trademark + design later.
- [ ] Confirm if AI drafting must follow firm-specific templates.
- [ ] Confirm approval process: paralegal → attorney → client.

## Architecture

- [x] Select frontend framework. — React 19 + Vite + Tailwind v4 (specs 006–008)
- [x] Select backend framework. — FastAPI (specs 001–005)
- [x] Select database. — Postgres with RLS (ADR-0004)
- [x] Select document storage. — LocalDiskStorage, S3 later (spec 002)
- [x] Select OCR strategy. — Qwen3.5-9B via OpenRouter (ADR-0001, spec 003)
- [x] Select LLM strategy. — OpenRouter text model, reuses OCR client (spec 005)
- [ ] Decide vector store. — pgvector deferred to Phase 2 (spec 005 non-goals)
- [x] Define tenancy model. — Postgres RLS, firm_id per request (ADR-0004)
- [ ] Define audit event taxonomy. — no audit table yet; needs a feature spec
- [ ] Define backup/retention policy. — pending KVKK review (system/security_kvkk.md is Draft)

## MVP Build

- [x] Implement workspace. — firms table (spec 001)
- [x] Implement auth/RBAC. — JWT + RLS (spec 001)
- [x] Implement matter CRUD. — patent_files CRUD (spec 002)
- [x] Implement document upload. — multipart upload + OCR enqueue (specs 002–003)
- [ ] Implement manual deadlines. — extraction creates deadlines, but no manual creation route/UI; needs a feature spec
- [x] Implement AI Draft Studio skeleton. — 3 templates, prompt builder, task (spec 005)
- [x] Implement draft review state. — pending → ready via WebSocket (specs 005/007)
- [ ] Implement audit logs. — no audit table; needs a feature spec
- [ ] Implement CSV import. — ADR-003 exists, no feature spec
- [x] Implement basic dashboard. — file list + stat cards (specs 006–008)

## Research

- [ ] Validate Turkish patent deadline rules with qualified IP attorney.
- [ ] Research EPATS integration limits.
- [ ] Research Marksoft export/integration options.
- [ ] Research KVKK requirements for legal/client data.
- [ ] Benchmark competitor UX patterns.
