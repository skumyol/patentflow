# Integration Strategy

Status: Living document  
Spec ID: SYS-INT-001

## Integration philosophy

Integrate gradually. Do not make MVP dependent on unavailable APIs or private systems.

## MVP integrations

### CSV / Excel import

First-class import path for Marksoft exports or manually prepared data.

### Email export

Generate draft copy or downloadable `.eml` later. Do not send automatically in MVP unless approved.

### Calendar export

Create `.ics` files or Google/Outlook sync for deadlines.

## Later integrations

### Marksoft bridge

Possible modes:

1. CSV import/export
2. Database read-only connector
3. API connector if available
4. RPA-style bridge only if legally and operationally approved

### EPATS helper

Possible modes:

1. Checklist preparation only
2. Deep link/document packet preparation
3. Browser automation only with explicit legal approval
4. Official API only if available

## Integration risk

The system must remain valuable without direct Marksoft or EPATS integration.

---

## Implementation status (2026-08-10)

| Integration | State |
|---|---|
| CSV / Excel import | **Built** (spec 015) — dry run, Turkish/English header aliases, dedup, per-row errors. XLSX not built |
| Calendar export | **Built** (spec 017) — `.ics` feed with token auth |
| Email | **Built** (spec 020) — per-firm SMTP with Fernet-encrypted passwords, HTML multipart |
| SMS | **Built** (spec 021) — iletiMerkezi gateway for deadline reminders |
| Marksoft bridge | **Built** (spec 026) — read-only connector for matter sync |
| EPATS helper | **Built** (spec 031) — checklist preparation/tracking only (ADR-0013 blocks filing) |
| ETEBS tebliğ ingest | **Built** (spec 019) — two-phase fetch-and-persist (ADR-0012) |
| Prior-art search | **Built** (spec 033) — BigQuery TR corpus + pgvector semantic search |
| Classification suggestion | **Built** (spec 034) — LLM-assisted CPC/IPC code suggestion |
| Google / Outlook sync | **Not built** — `.ics` export only |

The product remains fully usable with no Marksoft or EPATS integration, as this document requires.
