# Target architecture (MVP-scoped)

This supersedes the original planning doc's "Production" column for anything
not yet evidence-backed. It exists so a junior picking up week-2 work isn't
building toward a Kubernetes cluster that isn't funded or needed yet.

Runtime/language/framework versions are pinned separately in
[`versions.md`](versions.md) — checked against live releases, not assumed.
Don't scaffold `backend/`/`frontend/` from an older tutorial's version
numbers; check that file first.

## What we're actually building first

| Layer | MVP choice | Not yet — revisit when |
|---|---|---|
| Backend | FastAPI, single instance | Horizontal scale — when p95 latency or CPU says so, not on a calendar date |
| Task queue | Procrastinate (Postgres-backed) | Redis-backed queue — when job volume/latency actually requires it ([ADR-0002](../adr/0002-task-queue-procrastinate.md)) |
| Deployment | Docker Compose on a single VPS | EKS/Terraform/ArgoCD — when there's a dedicated ops person and multi-service scale to justify it ([ADR-0003](../adr/0003-mvp-deployment-vps-not-k8s.md)) |
| OCR/VLM | Qwen3.5-9B via OpenRouter, single provider | Fallback model (MonkeyOCR/Paddle) — only if shadow-mode data shows the primary failing on Turkish patent docs ([ADR-0001](../adr/0001-ocr-vlm-model-selection.md)) |
| Storage | Local disk, behind a `Storage` interface (`save`/`get`/`delete`) | S3 — swap the implementation behind the same interface, not a rewrite |
| Observability | stdout logs + whatever the VPS host gives you | Prometheus/Grafana/ELK — pick **one**, when you have enough traffic that grepping logs stops working |
| Multi-tenancy | Postgres Row-Level Security, enforced from the first table | — this is not deferred; see [ADR-0004](../adr/0004-tenant-isolation-row-level-security.md) |

Fine-tuning, billing, i18n, multi-region: not planned here at all. They get
a spec the day there's a validated need (a second paying firm, a measured
accuracy gap RAG+prompting can't close, etc.), not on a week number. The
client portal *was* in this list but shipped as spec 010 / ADR-0007.

## Non-negotiable from day one (not phased in later)

- **Tenant isolation.** Every tenant-scoped table is protected by Postgres RLS
  keyed on `firm_id`. A missing `WHERE firm_id = ?` must be a permission
  error, not a data leak, even if application code forgets the filter.
- **Storage behind an interface.** MVP uses local disk; the interface is the
  same one prod will use for S3. Two methods, not a rewrite later.
- **Audit log.** Append-only record of who accessed/downloaded which
  document. Legal correspondence for other firms' clients is the highest-
  sensitivity data this system touches.
- **File upload validation.** Type/size limits and a scan step before an
  uploaded document is processed or stored — these are third-party files.
- **CI from the first commit of actual code.** Lint + unit tests run on every
  push. Not deferred to "Phase 2 production hardening."
- **A restore drill the same week a real database goes live**, not scheduled
  for week 19 of a 20-week plan. An untested backup isn't a backup.

## What a spec must not skip

Every spec in `docs/specs/` for backend work must state: which table(s) it
touches and confirm RLS/`firm_id` scoping applies, what test(s) prove the
acceptance criteria, and whether it introduces a new dependency (→ needs an
ADR).
