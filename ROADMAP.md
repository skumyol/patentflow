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

Build:

- Auth and firm workspace
- Matter list
- Patent matter cockpit
- Document upload
- Manual deadline entry
- Audit log
- CSV import

Exit criteria:

- User can create, import, view, edit, and audit patent matters.
- User can upload documents to a matter.
- User can create and track deadlines manually.

## Phase 2 — AI Draft Studio + Parser

Duration: 4–6 weeks

Build:

- Official-letter extraction
- Deadline/action extraction
- AI Draft Studio
- Turkish petition template engine
- Client email generator
- Source-linked draft review
- Human approval workflow

Exit criteria:

- User can upload an official letter and receive extracted matter data, action items, and deadline candidates.
- User can generate a client email and petition draft from matter context.
- AI output cannot be exported as final without human approval.

## Phase 3 — Deadline Rule Engine

Duration: 4–8 weeks

Build:

- Deadline rule library
- Rule explainability
- Reminder engine
- Calendar integration
- Fee/renewal tracking
- Review queue for low-confidence deadlines

Exit criteria:

- Deadline suggestions show source, rule, date basis, and confidence.
- Human can override deadline with reason.
- Every deadline change creates an audit event.

## Phase 4 — Client Portal

Duration: 4–6 weeks

Build:

- Client portfolio view
- Matter status page
- Action requests
- Document sharing
- Client approval/rejection flow

Exit criteria:

- Client can view approved matter statuses and documents.
- Client can respond to requested actions.
- Internal confidential notes are never exposed.

## Phase 5 — Advanced Integrations and Patent Intelligence

Duration: TBD

Potential scope:

- Marksoft API/DB connector if permitted
- EPATS workflow helper if legally/technically possible
- Prior-art search assistant
- Claim comparison assistant
- CPC/IPC suggestion
- Portfolio analytics
