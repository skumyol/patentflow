# Architecture Decision Records

An ADR captures a decision that's expensive to reverse or affects more than
one PR: choice of database, queue, deployment target, external provider, or
a cross-cutting pattern (e.g. how tenant isolation is enforced). It is not
for "I picked `httpx` over `requests`" — that's a normal code review call.

Write one **before** the code, using [`template.md`](template.md). Number
sequentially: `NNNN-short-title.md`.

Every ADR states a **revisit trigger** — the concrete condition that means
"come back and reconsider this," not a vague "later." That's what turns an
ADR from a one-time opinion into something a junior can act on: they don't
need to guess whether a decision is still current, they check the trigger.

## Index

- [0000 — Record architecture decisions](0000-record-architecture-decisions.md)
- [0001 — OCR/VLM model selection](0001-ocr-vlm-model-selection.md)
- [0002 — Task queue: Procrastinate](0002-task-queue-procrastinate.md)
- [0003 — MVP deployment: VPS, not Kubernetes](0003-mvp-deployment-vps-not-k8s.md)
- [0004 — Tenant isolation via Postgres RLS](0004-tenant-isolation-row-level-security.md)
- [0005 — Merge spec repo into the implementation repo](0005-merge-spec-repo-into-implementation.md)
- [0006 — Serve SPA from backend](0006-serve-spa-from-backend.md)
- [0007 — Client portal access: second RLS dimension](0007-client-portal-access-second-rls-dimension.md)
- [0008 — IP scope: all types, not patent only](0008-ip-scope-all-types-not-patent-only.md)
- [0009 — Email infrastructure: configurable SMTP relay](0009-email-infrastructure-smtp-relay.md)
- [0010 — Marksoft local connector architecture](0010-marksoft-local-connector.md)
- [0011 — Integration as core product, not Phase 5](0011-integration-as-core-not-phase-5.md)
- [0012 — ETEBS one-download safety: persist-raw-then-parse](0012-etebs-one-download-safety.md)
- [0013 — Human-initiated ETEBS entry via e-imza](0013-human-initiated-etebs-eimza.md) — **Proposed, pending attorney confirmation**
- [0015 — Expanded email architecture: per-firm SMTP, HTML, hosted API option](0015-expanded-email-architecture.md)
- [0016 — SMS gateway: iletiMerkezi](0016-sms-gateway-iletimerkezi.md)

### Imported from the spec repo (`ADR-NNN-` naming)

These came from `patentflow-tr-spec-driven-repo` during the merge (ADR
0005) and keep their original names to preserve provenance.

- [ADR-001 — Modular monolith](ADR-001-modular-monolith.md)
- [ADR-002 — Human review for AI](ADR-002-human-review-for-ai.md)
- [ADR-003 — CSV import before direct Marksoft integration](ADR-003-csv-import-before-direct-marksoft-integration.md)
- [ADR-004 — Server-rendered Python stack](ADR-004-server-rendered-python-stack.md) — **superseded** by ADR-0006
- [ADR-005 — Deadline rules as reviewable data](ADR-005-deadline-rules-as-reviewable-data.md)
- [ADR-006 — AI provider and offline fallback](ADR-006-ai-provider-and-offline-fallback.md)
