# 0011 — Integration as core product, not Phase 5

Status: Proposed

## Context

The original roadmap (ROADMAP.md) placed Marksoft/EPATS integration in
Phase 5 ("Advanced Integrations"), framed as optional future work after
AI drafting (Phase 2) and the deadline rule engine (Phase 3). The README
described PatentFlow as an "AI-assisted platform for Turkish patent
operations" where the user manually uploads a TÜRKPATENT letter and AI
extracts information from it.

Customer feedback from Mert (Yedi Kıta Patent, 2026-08-07) invalidated
this framing. His highest-value workflow is not AI drafting — it is:

**TÜRKPATENT tebligat → Marksoft → client email → deadline/reminder →
follow-up → escalation**

He spends 3–4 hours/day processing 20–25 tebliğ manually (download,
upload to Marksoft, email clients). He explicitly asked the system to
"retrieve the documents for me" rather than requiring manual upload.

Simultaneously, research uncovered two APIs that make this workflow
technically achievable now, not aspirationally:

1. **ETEBS REST API** — returns structured notification metadata
   (`DOSYA_NO`, `DOSYA_TURU`, `TEBLIG_TARIHI`, etc.) and document
   downloads. Already implemented (spec 019).
2. **Marksoft local Web API** (`localhost:8080`) — read-only access to
   the customer's Marksoft matter data (`viewmarkalarim`,
   `basvuruno`). Architecture addressed in ADR-0010.

The customer is not asking for "another AI drafting tool." They are
asking for an automation and safety layer around their daily IP
operations workflow. AI extraction is one enabling component within
that workflow, not the product's core proposition.

## Decision

**Reframe the product as an operations automation and safety layer for
Turkish IP practices, with integration as core functionality. AI is an
enabling technology, not the core value proposition.**

The new product thesis:

> Every official communication handled. Every client informed. Every
> critical deadline under control.

Concretely:

1. **ETEBS auto-ingest is core, not advanced.** The daily tebliğ pull
   (spec 019, already built) is the product's entry point, not a
   future-phase add-on. The user enters today's ETEBS token once;
   PatentFlow retrieves, classifies, and triages everything
   automatically.

2. **Marksoft matter-matching is core.** Incoming tebliğ are matched
   against existing Marksoft matters (ADR-0010) before creating new
   ones. Unmatched items go to an exception queue.

3. **Client email automation is core.** The tebliğ workflow produces
   pre-populated client notification emails for operator approval,
   not manual composition.

4. **Zero-miss deadline control is core.** The reminder system is not
   a sidebar widget — it is an acknowledgement-and-escalation control
   system with an audit trail (shown, acknowledged, resolved).

5. **AI extraction supports the workflow, it is not the workflow.**
   OCR + extraction (spec 003) and AI drafting (spec 005) remain
   valuable as components that feed the automation pipeline, but they
   are not the product's headline capability.

The MVP killer workflow becomes:

1. User enters today's ETEBS token → PatentFlow pulls all notifications.
2. PatentFlow matches each `DOSYA_NO` to Marksoft → unmatched to
   exception queue.
3. PatentFlow classifies correspondence and identifies action items.
4. Operator reviews one inbox (25 rows with confidence indicators).
5. PatentFlow prepares client emails → operator approves.
6. Deadlines and reminders created automatically, linked to source.
7. Reminder engine escalates until resolved.

Pilot success target: 25 tebligat processed in < 30 minutes of operator
time, 0 silent failures.

## Alternatives considered

- **Keep AI drafting as the headline, integration as Phase 5.**
  Rejected: the customer explicitly validated integration as their
  highest-value need. Shipping AI features first and integration later
  builds a product the customer didn't ask for.

- **Rebrand entirely (new product name, drop "Patent").** Rejected for
  now: "PatentFlow" is established and the scope expansion to all IP
  types is handled by ADR-0008 (keep the name, support all types).
  A rename is branding churn with no customer benefit at this stage.

- **Drop AI features entirely.** Rejected: AI extraction is a genuine
  component of the automation workflow (classifying tebliğ, extracting
  deadlines/fees). The point is that AI is *in service of* the
  workflow, not the product itself.

## Consequences

**Easier:**
- Product priorities align with customer-validated ROI (3–4 hours →
  < 30 minutes).
- The ETEBS pipeline (spec 019, already built) becomes the product's
  front door rather than a side feature.
- The roadmap has a clear north star: the end-to-end tebliğ workflow,
  not a collection of independent features.

**Harder:**
- The Marksoft local connector (ADR-0010) is a new deployable that
  runs on customer infrastructure — distribution and maintenance
  burden.
- Client email automation requires the email infrastructure (spec 020)
  and KVKK-compliant SMTP (ADR-0009) to be finalized.
- The zero-miss reminder system is a larger build than the current
  spec 021 (acknowledgement UI, escalation routing, audit trail).
- Documentation (README, product brief, system specs) needs updating
  to reflect the new thesis.

**Locked in:**
- Integration is core, not deferred. Future feature decisions are
  evaluated against "does this serve the tebliğ workflow?" before
  "does this add AI capability?"

## Revisit trigger

- A second customer firm has a fundamentally different workflow (e.g.
  no Marksoft, no ETEBS access) → the integration-centric thesis may
  need to generalize.
- AI drafting becomes the primary differentiator in competitive
  evaluation → reassess whether AI should return to the headline.
- The tebliğ workflow proves infeasible for a technical reason (ETEBS
  API withdrawn, Marksoft blocks API access) → fall back to the
  upload-and-extract model.
