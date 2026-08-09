# Product Roadmap

## Phase 0 — Discovery and Validation

Duration: 2–3 weeks

Goals:

- Collect anonymized patent cases from the client.
- Map actual Marksoft workflows with screenshots.
- Gather examples of official letters, petitions, client emails, and deadline checklists.
- Confirm deployment constraints: cloud, private server, Turkish/EU data region.
- Confirm whether the product is a Marksoft companion, Marksoft replacement, or client-facing product.

Deliverables:

- Validated workflow map
- Data import sample
- AI drafting benchmark set
- MVP scope freeze
- Risk register

## Phase 1 — MVP Foundation

Duration: 4–6 weeks
Status: **Done** (specs 001, 002, 006–008, 011–015)

Build:

- [x] Auth and firm workspace — spec 001
- [x] Matter list — spec 002
- [x] Patent matter cockpit — specs 002, 007
- [x] Document upload — specs 002, 003
- [x] Manual deadline entry — spec 013
- [x] Audit log — spec 014
- [x] CSV import — spec 015
- [x] Change own password — specs 011, 012
- [x] Reports dashboard — spec 018 (cross-cutting; surfaced here as it ships with the foundation)

Exit criteria:

- User can create, import, view, edit, and audit patent matters.
- User can upload documents to a matter.
- User can create and track deadlines manually.

## Phase 2 — AI Draft Studio + Parser

Duration: 4–6 weeks
Status: **Done** (specs 003, 004, 005, 016)

Build:

- [x] Official-letter extraction — spec 003 (OCR via Qwen3.5-9B)
- [x] Deadline/action extraction — spec 004
- [x] AI Draft Studio — spec 005
- [x] Turkish petition template engine — spec 005 (3 templates)
- [x] Client email generator — spec 005
- [x] Source-linked draft review — spec 016
- [x] Human approval workflow — specs 005, 016 (pending → ready, no export without approval)

Exit criteria:

- User can upload an official letter and receive extracted matter data, action items, and deadline candidates.
- User can generate a client email and petition draft from matter context.
- AI output cannot be exported as final without human approval.

## Phase 3 — Deadline Rule Engine

Duration: 4–8 weeks
Status: **Partially implemented** — 017 (.ics export, Done), 020/021 (reminder engine + email infra, Done per ADR-0009), 022 (urgency alerts, Done), 023 (rule library + explainability + review queue, Done), 029 (configurable per-firm rules, Done). Fee/renewal tracking (spec 030, Approved) is the remaining item.

Build:

- [x] Deadline rule library — spec 023 (Done)
- [x] Configurable per-firm deadline rules — spec 029 (Done: DB-backed
      `deadline_rule_configs` table with RLS, lazy seeding on first
      `GET /api/deadline-rules`, CRUD endpoints with audit events,
      extraction engine consults firm rules with pre-seed fallback)
- [x] Rule explainability — spec 023 (Done)
- [x] Reminder engine — specs 020 (email infra) + 021 (reminder engine) done (ADR-0009)
- [x] Calendar integration — spec 017 (.ics export, Done)
- [ ] Fee/renewal tracking — **spec-ready** (rules are in Law 6769
      Arts. 101/104/105; 2026 fee tariff published 31 Dec 2025). The
      annuity rules are statute, not attorney judgment — what needs
      attorney sign-off is the edge cases (EP validation conditional
      extension, pre-2017 Decree-Law-551 applications, surcharge base
      formula). See `docs/research/2026-08-turkish-patent-operations-research.md`
      §1.2 and §6 for the full rule set and fee-schedule architecture.
- [x] Review queue for low-confidence deadlines — spec 023 (Done)
- [x] In-app deadline urgency alerts — spec 022 (Done)

Exit criteria:

- Deadline suggestions show source, rule, date basis, and confidence.
- Human can override deadline with reason.
- Every deadline change creates an audit event.

## Phase 4 — Client Portal

Duration: 4–6 weeks
Status: **Done** (spec 010, ADR-0007 — client portal access as a second RLS dimension)

Build:

- [x] Client portfolio view — spec 010
- [x] Matter status page — spec 010
- [x] Action requests — spec 010
- [x] Document sharing — spec 010 (approved documents only)
- [x] Client approval/rejection flow — spec 010

Exit criteria:

- Client can view approved matter statuses and documents.
- Client can respond to requested actions.
- Internal confidential notes are never exposed.

## Phase 5 — Operations automation (integration as core)

Duration: 4–6 weeks (overlaps Phase 3/4)
Status: **Done** — per ADR-0011 (integration as core product, not
Phase 5). ETEBS retrieval, Marksoft connector, client email automation,
and zero-miss escalation are all implemented.

> **Reframing (ADR-0011):** the customer's highest-value workflow is not
> AI drafting — it is `TÜRKPATENT tebligat → Marksoft → client email →
> deadline/reminder → escalation`. Integration is core functionality, not
> a future-phase add-on. This phase was renamed from "Advanced
> Integrations and Patent Intelligence" to reflect that.

Build:

- [x] ETEBS tebliğ auto-ingest — spec 019 (Done: client, task, router, tests)
      - **[ADR-0012]** one-download safety revision (persist-raw-then-parse,
        two-phase task, `etebs_downloads` ledger) — Done:
        `fetch_and_persist_etebs` (retry=0, per-evrak commit) →
        `process_etebs_downloads` (retry=2, storage-only), 005 reuse/fail
        handling, loss-window regression test.
- [x] ETEBS token-paste + tebliğ dashboard — spec 025 (Done: per-firm
      token storage, connected status with expiry countdown, tebliğ inbox
      with triage tags, 14 integration tests + frontend rewrite).
- [x] Marksoft local connector — ADR-0010 (Accepted: outbound-HTTPS
      connector on customer machine, `marksoft_matters` cache table,
      `POST /api/marksoft/sync` endpoint, API key auth, matter matching
      in ETEBS ingestion, connector agent script).
- [x] Client email automation from tebliğ workflow — spec 027 (Done:
      auto-generate queued client email draft on ETEBS ingest when matter
      has `client_user_id`, deduplication by evrak_no + template_key).
- [x] Zero-miss reminder/escalation with audit trail — spec 028 (Done:
      `deadline.escalated` audit event for overdue deadlines, deduplicated
      by deadline_id + reminder_level).

Exit criteria (pilot target, per ADR-0011):

- 25 tebligat processed in < 30 minutes of operator time, 0 silent failures.
- Operator enters today's ETEBS token once → PatentFlow pulls, matches,
  triages, and prepares client emails for approval.
- Unmatched tebliğ go to an exception queue, not silent matter creation.

## Phase 6 — Patent intelligence (research / blocked)

Duration: TBD
Status: Research only. Items here are not customer-validated as
higher-value than the Phase 5 workflow.

- [ ] EPATS workflow helper — `docs/research/epats_helper.md` (blocked on
      legal approval; checklist/tracking only, no automated filing).
      ADR-0013 (human-initiated e-imza ETEBS entry) remains Proposed,
      pending attorney confirmation — the legal question is unchanged.
- [ ] Prior-art search assistant — `docs/research/prior_art_search.md`
      (still needs licensed patent corpus + vector-store decision; a
      community MCP server for TÜRKPATENT search exists at
      `markapatent-mcp.fastmcp.app` but covers only Turkish filings)
- [ ] Claim comparison assistant — `docs/research/claim_comparison.md`
- [ ] CPC/IPC suggestion
- [ ] Portfolio analytics

> **Marksoft API finding (2026-08-09):** Marksoft now exposes a public
> read-only Research API at `api.marksoft.com.tr` (trademark/patent/design
> search + detail, APIKEY required, free). This is separate from the
> localhost Web API used by ADR-0010's connector. Neither API supports
> write-back — matter/deadline creation in Marksoft remains blocked on
> Marksoft cooperation. The public API could be used for TÜRKPATENT
> register status enrichment (is this patent still valid?) without the
> local connector. See `docs/research/marksoft_bridge.md` for details.
