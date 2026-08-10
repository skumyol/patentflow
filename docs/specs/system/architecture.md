# Architecture

Status: Living document  
Owner: Software Architect  
Spec ID: SYS-ARCH-001

## Recommended MVP architecture

```text
Web Client
  ↓
Backend API
  ↓
PostgreSQL
  ↓
Document Storage
  ↓
AI Orchestration Layer
  ↓
LLM Provider / Private Model
  ↓
Vector Search / Full Text Search
```

## Frontend

Recommended: React / Next.js

Responsibilities:

- Matter dashboard
- Matter cockpit
- Document upload
- AI Draft Studio
- Deadline review
- Client portal
- Admin templates

## Backend

Recommended: Python FastAPI or Node.js/NestJS

Responsibilities:

- Auth/RBAC
- Matter APIs
- Document APIs
- Deadline rules
- AI orchestration
- Audit events
- Integration workers
- Export generation

## Database

Recommended: PostgreSQL

Why:

- Strong relational model for legal matters
- Transaction safety
- JSONB support for extracted metadata
- Mature audit and reporting patterns

## Document storage

Options:

1. S3-compatible object storage
2. Private server storage
3. Managed cloud storage in approved region

Requirements:

- Encryption at rest
- Virus scan pipeline
- File versioning
- Matter-level access
- Retention/deletion policy

## Search

MVP:

- PostgreSQL full-text search for matter and document metadata

Phase 2:

- Vector store for matter-level RAG
- Hybrid search over document chunks

## AI orchestration

Responsibilities:

- Retrieve permitted matter context
- Compose prompt according to prompt contract
- Call LLM
- Validate structured output
- Persist AI result
- Attach source references
- Force human review

## Background jobs

Use a worker queue for:

- OCR
- document parsing
- embeddings
- deadline reminder jobs
- email notifications
- imports
- export generation

## Deployment options

### Option A: Cloud SaaS

Pros: faster, scalable, easier updates  
Cons: may raise confidentiality/KVKK concerns

### Option B: Private cloud / dedicated tenant

Pros: stronger client comfort  
Cons: more expensive to operate

### Option C: On-premise / client server

Pros: maximum control  
Cons: harder updates, more support burden

## Recommended starting decision

Start with a dedicated cloud/private deployment architecture but keep components containerized so on-premise remains possible later.

---

## Implementation status (2026-08-10)

The product is built as a FastAPI backend + React SPA, deployed via
Docker Compose on a single VPS — see [ADR-0003](../../adr/0003-mvp-deployment-vps-not-k8s.md)
and [ADR-0006](../../adr/0006-serve-spa-from-backend.md).

| Layer | Recommended | As built |
|---|---|---|
| Web client | React / Next.js | React SPA (Vite, TypeScript 7) served at `/app` by the backend |
| Backend | FastAPI or NestJS | FastAPI + SQLAlchemy 2 (`app/main.py`), 19 routers |
| Database | PostgreSQL | PostgreSQL 18 with RLS (ADR-0004), pgvector for semantic search |
| Document storage | S3-compatible or private server | Filesystem under `var/documents/` |
| AI orchestration | as specified | `app/ai_draft.py` — context → contract → LLM → validate → safety → source-link |
| LLM provider | TBD | OpenRouter (`openrouter_text_model`), per-firm AI toggle |
| Search | PostgreSQL full-text | Application-level filtering; full-text search not wired up |
| Vector search | Phase 2 | **Built** — pgvector + BGE-M3 embeddings (ADR-0018, spec 033) |
| Background jobs | worker queue | **Built** — Procrastinate for OCR, extraction, AI drafts, reminders, corpus sync |
| Deployment | Containerised | Docker Compose (`docker-compose.yml`), `run_dev.sh` / `run_prod.sh` |

### Not built from this document

- Encryption at rest and virus scanning on the document store.
- File versioning and retention/deletion policy.
- Full-text search (matter/document metadata search by keyword).
