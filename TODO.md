# Master TODO

## Immediate

- [x] Confirm product name and working brand. — PatentFlow TR (spec 008)
- [ ] Ask client for 5 anonymized patent files.
- [x] Ask client for 3 official TÜRKPATENT letters. — Received 4 example docs from Mert (2026-08-07): 2 noksan evrak (trademark fee), 1 YİDK decision (design opposition), 1 design certificate. See docs/example_documents/ and docs/research/2026-08-mert-customer-feedback.md.
- [ ] Ask client for 3 petitions/objections/defence samples.
- [ ] Ask client for Marksoft export sample.
- [x] Ask client whether system should be cloud or private server. — VPS (ADR-0003)
- [x] Confirm Turkish, English, or bilingual UI. — Turkish (specs 006–008)
- [x] Confirm if focus is patent only or patent + trademark + design later. — **NOT patent-only**: Mert's documents are 3 trademark/design, 1 design. Needs ADR-0008 for scope expansion. See docs/research/2026-08-mert-customer-feedback.md.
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
- [x] Define audit event taxonomy. — spec 014 (audit_events table + 10 actions)
- [ ] Define backup/retention policy. — pending KVKK review (system/security_kvkk.md is Draft)

## MVP Build

- [x] Implement workspace. — firms table (spec 001)
- [x] Implement auth/RBAC. — JWT + RLS (spec 001)
- [x] Implement matter CRUD. — patent_files CRUD (spec 002)
- [x] Implement document upload. — multipart upload + OCR enqueue (specs 002–003)
- [x] Implement manual deadlines. — spec 013 (create/update/complete UI + routes)
- [x] Implement AI Draft Studio skeleton. — 3 templates, prompt builder, task (spec 005)
- [x] Implement draft review state. — pending → ready via WebSocket (specs 005/007)
- [x] Implement audit logs. — spec 014 (audit_events table + 10 actions + RLS + UI)
- [x] Implement CSV import. — spec 015 (two-step preview/confirm, stateless)
- [x] Implement basic dashboard. — file list + stat cards (specs 006–008)

## Research

- [ ] Validate Turkish patent deadline rules with qualified IP attorney.
- [x] Research EPATS integration limits. — Done; see docs/research/2026-08-turkish-patent-operations-research.md §3. No public filing API; ETEBS tebligat API confirmed (technical doc received 2026-08-07, implemented in spec 019).
- [x] Research Marksoft export/integration options. — Done; public API has patent search/detail but no docket write-back; see §4 of research note.
- [x] Research KVKK requirements for legal/client data. — Done; OpenRouter public DPA mismatched; cross-border transfer needs KVKK standard contract; see §2.3 of research note.
- [ ] Benchmark competitor UX patterns.

## Customer feedback (Mert, Yedi Kıta Patent, 2026-08-07)

- [x] Write spec 022 — in-app deadline urgency alerts (visual escalation + sound). — Spec written, Approved, and implemented: backend urgency endpoint, nav badge, sound alert, dashboard banner, pulsing dot on Geciken section. 12 tests passing.
- [x] Write spec 023 — deadline rule library, explainability, review queue. — Spec written, Approved, and implemented: `app/deadlines.py` rule library (5 rules, all unverified per ADR-005), explainability columns on `Deadline` (rule_id, basis_date, offset_days, confidence, previous_due_date), `GET /deadlines/review` + `POST /deadlines/{id}/approve` endpoints, PATCH override requires reason for rule-derived deadlines. 39 tests passing (10 unit + 9 integration).
- [x] Contact TÜRKPATENT to confirm ETEBS API spec and commercial-use permission (unblocks spec 019 — ETEBS auto-ingest). — Technical document received from Mert 2026-08-07. Spec 019 written and implemented.
- [x] Write spec 019 — ETEBS tebliğ auto-ingest. — Done: client (`app/etebs.py`), task (`pull_etebs_notifications`), router (`app/routers/etebs.py`), 22 tests passing. See docs/specs/09-integrations/019-etebs-teblig-ingest.md.
- [x] Implement spec 017 — .ics calendar export. — Done: `app/ics.py` generator, `GET /deadlines.ics` endpoint with query-param token auth, "Takvime Aktar" button on DeadlinesPage. 9 tests passing.
- [x] Write ADR-0008 — scope: patent-only vs all IP types (trademark + design). Mert's docs are 3/4 trademark/design. — Accepted. Spec 024 implemented: ip_type column on patent_files, ETEBS dosya_turu mapping, CSV import column, UI badge + filter.
- [x] Write ADR for email infrastructure (provider choice, KVKK review, bounce handling). — ADR-0009 Accepted: configurable SMTP relay, no hosted API, Procrastinate task, plain-text only, log-based bounce handling. KVKK compliance is the operator's choice (Turkish SMTP relay = no cross-border transfer).
- [x] Write spec 020 — outbound email infrastructure. — Done: `emails` table with RLS, `app/email.py` + `app/email_templates.py`, `send_email_task` Procrastinate task, `aiosmtplib` dependency, 9 tests passing.
- [x] Write spec 021 — deadline reminder engine (email + in-app, configurable reminder dates, escalation). Depends on 020. — Done: `app/reminders.py`, `send_deadline_reminders` task, reminder days 30/14/7/1 (env-configurable), overdue escalation (day -1 + weekly), deduplication via email log metadata, `pending`-only (not `needs_review`), 24 tests passing.
- [x] Implement spec 025 — ETEBS token-paste + tebliğ dashboard. — Done: per-firm `etebs_token` column on `firms`, `POST /etebs/token` + `GET /etebs/status` (connected/expiry/last-pull) + `GET /etebs/inbox` (triage table with review_state tags), `ETEBSPage.tsx` rewrite (two-state UI: paste token → connected dashboard with inbox), env-var fallback for pilot compatibility, 14 integration tests + 9 unit tests passing.
- [x] Implement Marksoft local connector — ADR-0010 / spec 026. — Done: `MarksoftMatter` model + `marksoft_api_key` on `Firm`, Alembic migration `f3a2c1e8b9d4`, `POST /api/marksoft/sync` (API key auth), `POST/DELETE /api/marksoft/key` (staff-only JWT), `GET /api/marksoft/matters` (staff-only), connector agent script (`connector/marksoft_connector.py`), ETEBS `_find_or_create_file` consults Marksoft cache, 11 integration tests + unit tests passing.
- [x] Implement client email automation from tebliğ workflow — spec 027. — Done: `tebligat_client_notify` email template, `_generate_client_tebligat_email` in `process_etebs_downloads` (triggers when matter has `client_user_id`), deduplication by evrak_no + template_key, audit event `tebligat.email_draft`, 2 unit tests passing.
- [x] Implement zero-miss reminder/escalation with audit trail — spec 028. — Done: `deadline.escalated` audit event for overdue deadlines in `send_deadline_reminders` task, deduplicated by deadline_id + reminder_level via `_escalation_already_recorded`, 3 integration tests passing.
- [x] Document EPATS e-imza login flow. — 6 screenshots received from Mert (2026-08-07, e-Devlet OAuth → işlem kodu → e-imza app → cert → PIN → consent). Documented in docs/research/2026-08-etebs-api-findings.md §2.1; referenced from ADR-0013 approach 1.
- [ ] Contact Marksoft for private API / file-sync arrangement (Mert wants auto-upload to Marksoft — blocked on no public write API).
- [ ] Ask Mert for Marksoft CSV export sample (still needed for spec 015 validation).
- [ ] ADR-0013 attorney confirmation: is third-party-software-initiated ETEBS entry legally equivalent to deliberate human receipt? (Blocks any e-imza automation code.)
