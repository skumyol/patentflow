# Marksoft Bridge

Status: Research (updated 2026-08-09)
Feature ID: FEAT-INT-MARKSOFT-001

> Ported from the archived spec repo (`specs/modules/08_integrations/marksoft_bridge.md`).
> This is a research item, not a build spec. The MVP ships without it (ADR-0003
> chose CSV import as the stopgap). ADR-0010 (local connector) is Accepted and
> implemented for read-only matter matching.

## Goal

Allow PatentFlow TR to complement Marksoft without requiring full replacement.

## MVP approach

CSV/Excel import and export. (Implemented for CSV — spec 015.)

## Current state (ADR-0010, implemented)

A local connector agent runs on the customer's Marksoft machine, polls
the Marksoft localhost Web API (`http://localhost:8080`, `gettables` /
`getdata`, Basic Auth), and pushes the matter list to the PatentFlow VPS
via outbound HTTPS. The VPS stores it in a `marksoft_matters` cache
table for ETEBS matter matching. This is **read-only** — no
insert/update/upload endpoints are documented on the localhost API.

## Marksoft public Research API (new finding, 2026-08-09)

Marksoft exposes a **second, public API** at `api.marksoft.com.tr`,
documented at <https://api.marksoft.com.tr/>. This is separate from the
localhost Web API used by ADR-0010:

| | Localhost Web API (ADR-0010) | Public Research API |
|---|---|---|
| URL | `http://localhost:8080` (customer machine) | `https://api.marksoft.com.tr/v1/research.php` |
| Auth | Marksoft username/password (Basic) | APIKEY (32-char, free, request from Marksoft) |
| Capabilities | `gettables`, `getdata` (read-only matter data) | `trademark-search`, `patent-search`, `design-search`, `patent-detail` (read-only TÜRKPATENT register search) |
| Write-back | No | No |
| Network | Local only (connector bridges to VPS) | Public internet (VPS can call directly) |

The public API provides **TÜRKPATENT register search**, not Marksoft
matter management. It returns register data (application no, filing
date, legal status, owner, agent, classification) for trademarks,
patents, and designs. The `patent-detail` endpoint returns full patent
register status including lapse/invalidity reasons (e.g. "Yıllık Ücretin
Ödenmemesi Nedeniyle Geçersizlik" = lapsed for non-payment of annuity).

**Potential use:** enrich PatentFlow matters with current TÜRKPATENT
register status without relying on the local connector or manual CSV
import. This would let PatentFlow show "is this patent still valid?"
and surface lapsed patents for client attention. Requires an APIKEY
from Marksoft (free, but must contact them).

**Write-back remains blocked.** Neither API supports creating or
updating matters, deadlines, or documents in Marksoft. The "Data to
export" section below remains aspirational until Marksoft exposes write
endpoints.

### ADR-0010 revisit trigger status

ADR-0010's revisit trigger "Marksoft exposes a public/cloud API (not
localhost) → the connector is no longer needed; the VPS can call
Marksoft directly" has **partially fired**: a public API exists, but it
is search-only (register data), not matter management. The local
connector is still needed for matter matching. ADR-0010 should not be
superseded — it should be extended with a note that the public Research
API is a complementary data source, not a replacement for the local
connector.

## Potential later approaches

### Read-only database connector

Only if client and Marksoft licensing/technical terms permit. (Superseded
by ADR-0010's Web API connector — direct DB access rejected.)

### API connector (write-back)

**Still blocked.** Neither the localhost Web API nor the public Research
API exposes write endpoints. Marksoft cooperation required.

### Secure file-sync connector

Scheduled export/import from Marksoft reports. (CSV import exists as
spec 015; continuous sync is ADR-0010's connector.)

### RPA/browser automation

Not recommended unless no other option and legally approved.

## Data to import

- Client
- Matter
- Application number
- Internal reference
- Filing date
- Status
- Responsible user
- Deadlines
- Document references if available

## Data to export

- AI draft metadata
- Matter status updates
- Deadline review updates
- Client communications
- Report CSVs

> **Blocked on write-back:** none of this is possible until Marksoft
> exposes write endpoints. The public Research API does not help here —
> it is a TÜRKPATENT register search, not a Marksoft data management
> API.

## Risks

- Marksoft data model unknown.
- Host-IP installation implies private environment.
- Direct DB access may violate license/support terms.
- Data sync conflicts.
- Public Research API may have rate limits or terms of use not yet
  reviewed (APIKEY is free but terms are undocumented on the public
  site).

## Open questions for Mert/client

1. ~~Can Marksoft export matter lists to CSV/XLSX?~~ **Yes** (CSV import
   implemented, spec 015).
2. Can it export deadline data? — **Still open.** The localhost Web API
   exposes `viewmarkalarim` but deadline-specific views are unconfirmed.
3. Can it export documents or document paths? — **Still open.**
4. ~~Does Marksoft have an API?~~ **Yes — two:**
   - Localhost Web API (`localhost:8080`, read-only, used by ADR-0010
     connector).
   - Public Research API (`api.marksoft.com.tr`, read-only
     TÜRKPATENT register search, APIKEY required, free).
   - **Neither supports write-back.**
5. Is database access permitted? — **Rejected** (ADR-0010 chose Web API
   over direct DB access for licensing/security reasons).
6. What version do they use? — **Still open.**
7. Can screenshots of core screens be shared? — **Partially resolved:**
   customer screenshots of EPATS/e-imza flow are in
   `docs/research/2026-08-etebs-api-findings.md`; Marksoft screenshots
   still not shared.
8. **(New)** Can the customer request an APIKEY for the public Research
   API (`api.marksoft.com.tr`) so PatentFlow can enrich matters with
   TÜRKPATENT register status?
9. **(New)** Does Marksoft have any plans to expose write endpoints
   (matter/deadline creation) on either API?
