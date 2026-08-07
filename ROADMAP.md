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
Status: **Partially implemented** — 017 (.ics export, Done), 022 (urgency alerts, Done), 023 (rule library + explainability + review queue, Done). Reminder engine still blocked on email infra (spec 020).

Build:

- [x] Deadline rule library — spec 023 (Done)
- [x] Rule explainability — spec 023 (Done)
- [ ] Reminder engine — specs 020 (email infra) + 021 (reminder engine) written, awaiting approval (ADR-0009)
- [x] Calendar integration — spec 017 (.ics export, Done)
- [ ] Fee/renewal tracking — no spec yet (needs attorney-verified rules)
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

## Phase 5 — Advanced Integrations and Patent Intelligence

Duration: TBD
Status: **Partially implemented** — 019 (ETEBS tebliğ auto-ingest, Done). Remaining items are research/blocked.

Build:

- [x] ETEBS tebliğ auto-ingest — spec 019 (Done: client, task, router, 22 tests)
- [ ] Marksoft API/DB connector if permitted
- [ ] EPATS workflow helper if legally/technically possible
- [ ] Prior-art search assistant
- [ ] Claim comparison assistant
- [ ] CPC/IPC suggestion
- [ ] Portfolio analytics
