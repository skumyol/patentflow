# Integration Strategy

Status: Draft  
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

## Implementation status (2026-08-02)

| Integration | State |
|---|---|
| CSV / Excel import | **CSV built** with dry run, Turkish and English header aliases, deduplication, and per-row error reporting. XLSX not built |
| Calendar export | **Not built** — `.ics` export specified but not yet implemented (spec 017) |
| Email export | **Not built** — no `.eml` generation and no sending, as specified for the MVP |
| Marksoft bridge | **Not built** — research item; blocked on a real export sample |
| EPATS helper | **Not built** — blocked on legal approval; nothing beyond checklist preparation may be built without it |
| Google / Outlook sync | **Not built** — export only |

The MVP remains fully usable with no Marksoft or EPATS integration, as this document requires.
