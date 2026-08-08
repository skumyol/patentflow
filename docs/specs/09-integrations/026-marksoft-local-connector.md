# Spec 026 — Marksoft Local Connector

Status: Implemented

## Problem

ETEBS tebliğ ingestion (spec 019) matches incoming `DOSYA_NO` to existing
matters by `application_no`. Without a matter list from the firm's practice
management system, every tebliğ creates a stub matter — even if the matter
already exists in Marksoft. This leads to duplicates and silent mismatches.

Marksoft exposes a localhost-only Web API (`http://localhost:8080`) that can
supply the matter list (`viewmarkalarim` with `basvuruno`). The VPS cannot
reach this API directly (ADR-0010).

## Solution

A lightweight connector agent runs on the customer's Marksoft machine. It
polls the local Marksoft Web API on a schedule and pushes the matter data to
the PatentFlow VPS via outbound HTTPS. The VPS stores the data in a
`marksoft_matters` cache table (tenant-scoped, RLS-protected). The ETEBS
ingestion task consults this cache when matching `DOSYA_NO` to matters.

### Architecture

```
Customer office                 PatentFlow VPS
─────────────────               ─────────────────
Marksoft localhost:8080
       ↑
PatentFlow Connector ──── HTTPS POST /api/marksoft/sync ──→ marksoft_matters cache
   (polls every 5 min)         (per-firm API key auth)
```

### Connector Agent

- **Location**: `connector/marksoft_connector.py`
- **Config**: Local `connector.ini` file with:
  - `vps_url` — PatentFlow VPS base URL
  - `api_key` — per-firm API key issued by PatentFlow
  - `marksoft_url` — local Marksoft API URL (default `http://localhost:8080`)
  - `marksoft_user` / `marksoft_password` — Basic Auth credentials
  - `poll_interval` — seconds between syncs (default 300)
- **Behaviour**: Queries `getdata?table=viewmarkalarim`, extracts
  `basvuruno` (application number) and other fields, POSTs the matter list
  to the VPS. Logs errors locally; retries with exponential backoff.
- **Security**: Never exposes ports publicly. Only outbound HTTPS. API key
  and Marksoft credentials stored only in the local config file.

### VPS Endpoint

**POST /api/marksoft/sync**

- Auth: `X-Firm-API-Key` header (per-firm API key, not JWT)
- Body: `{"matters": [{"application_no": "...", "title": "...", ...}, ...]}`
- Behaviour: Upserts each matter into `marksoft_matters` table. Deletes
  matters no longer present in the sync payload (soft delete via
  `last_seen_at` timestamp; stale rows are pruned after 24h).
- Response: `200 OK` with `{"synced": N, "pruned": M}`

### Database: `marksoft_matters` Table

| Column | Type | Notes |
|--------|------|-------|
| `id` | UUID PK | |
| `firm_id` | UUID FK→firms | RLS-scoped |
| `application_no` | Text | The Marksoft `basvuruno` |
| `title` | Text, nullable | Matter title |
| `applicant` | Text, nullable | Applicant name |
| `ip_type` | Text, nullable | Marksoft's matter type |
| `status` | Text, nullable | Marksoft's matter status |
| `raw_data` | JSONB | Full row from Marksoft |
| `last_seen_at` | DateTime | Updated on each sync |
| `created_at` | DateTime | |

Unique constraint: `(firm_id, application_no)`.

### ETEBS Integration

The ETEBS Phase 2 task (`process_etebs_downloads`) consults
`marksoft_matters` when matching `DOSYA_NO`:

1. Check `marksoft_matters` for a matching `application_no`.
2. If found, link the Document to the existing `PatentFile` (creating one
   if it doesn't exist yet, but marking it as Marksoft-verified).
3. If not found, fall back to the existing `_find_or_create_file` logic
   (stub matter creation). The tebliğ inbox shows these as "unmatched" for
   manual review.

### API Key Management

- The firm's API key is stored in `firms.marksoft_api_key` (encrypted at
  rest with the same Fernet key used for SMTP passwords).
- Issued via `POST /api/marksoft/key` (staff-only, JWT-authenticated).
- Revoked via `DELETE /api/marksoft/key` (staff-only).
- The connector sends the key in the `X-Firm-API-Key` header; the VPS
  resolves the firm from the key and sets `app.firm_id` for RLS.

## Acceptance Criteria

1. The connector agent can sync matter data from a mock Marksoft API to the
   VPS `marksoft_matters` table.
2. The sync endpoint authenticates via API key, not JWT.
3. Repeated syncs upsert (no duplicates) and prune stale matters.
4. ETEBS ingestion prefers Marksoft-verified matches over stub creation.
5. RLS policies on `marksoft_matters` match the existing tenant isolation
   pattern.
6. The connector runs as a standalone process with no VPS-side
   dependencies beyond the sync endpoint.
