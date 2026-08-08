# 0010 — Marksoft local connector architecture

Status: Accepted

## Context

Marksoft exposes a local Web API (`http://localhost:8080`) intended for
third-party applications to read Marksoft data. It authenticates via the
customer's Marksoft username/password (Basic Auth) and provides `gettables`
and `getdata` endpoints for querying tables/views like `viewmarkalarim`.

This API is **localhost-only** — it runs on the customer's Marksoft machine
inside their office network. PatentFlow's backend runs on a VPS
(ADR-0003). The VPS cannot reach `localhost:8080` on the customer's machine
because that address refers to the VPS itself, not the customer's office.

The customer (Mert, Yedi Kıta Patent) wants PatentFlow to match incoming
ETEBS tebliğ against existing Marksoft matters by application number, so
that unmatched documents go to an exception queue rather than silently
creating duplicate matters. The Marksoft Web API can supply the matter
list (`viewmarkalarim` with `basvuruno`), but only from inside the
customer's network.

The documented Marksoft Web API is **read-only** (`gettables`, `getdata`).
No insert/update/upload endpoint is documented. Write-back to Marksoft
(movements, documents, reminders) remains blocked on Marksoft cooperation
and is out of scope for this ADR.

## Decision

**Run a small connector agent on the customer's Marksoft machine that
polls the local Marksoft Web API and pushes results to the PatentFlow VPS
via outbound HTTPS.**

```
┌─────────────────────────────┐
│ Customer office             │
│                             │
│ Marksoft                    │
│ localhost:8080              │
│       ↑                     │
│ PatentFlow Local Connector  │
└──────────────┬──────────────┘
               │ outbound HTTPS (poll + push)
               ▼
┌─────────────────────────────┐
│ PatentFlow VPS              │
│                             │
│ matters / rules / reminders │
│ AI / email / audit          │
└─────────────────────────────┘
```

The connector is a lightweight process (Python script or small FastAPI
app) that:

1. Queries `http://localhost:8080/getdata` on a schedule (e.g. every 5
   minutes during business hours) to refresh the Marksoft matter list.
2. Pushes the matter data to a PatentFlow VPS endpoint
   (`POST /api/marksoft/sync`) via outbound HTTPS, authenticated with a
   per-firm API key.
3. Never exposes port 8080 publicly. The connector initiates only
   outbound connections; no inbound port needs to be opened on the
   customer's firewall.
4. Stores the API key and Marksoft credentials in a local config file
   on the customer's machine, not in the PatentFlow VPS database.

The VPS receives the matter data and stores it in a `marksoft_matters`
cache table (tenant-scoped, RLS-protected). The ETEBS ingestion task
(spec 019) consults this cache when matching `DOSYA_NO` to matters.
Unmatched documents go to an exception queue for manual review.

## Alternatives considered

- **VPS calls Marksoft API directly via VPN/tunnel.** Rejected: requires
  the customer to expose port 8080 or set up an inbound VPN, which is a
  security review burden for the firm's IT. The connector pattern keeps
  the customer's network closed — only outbound traffic.

- **Customer exports Marksoft CSV manually, uploads to PatentFlow.**
  Rejected as the primary mechanism: this is the manual workflow we're
  trying to eliminate. CSV import (spec 015) remains as a fallback for
  initial onboarding, but the connector provides continuous sync without
  daily manual steps.

- **PatentFlow reads Marksoft's database directly (ODBC/JDBC).**
  Rejected: direct DB access may violate Marksoft licensing/support
  terms, requires database credentials, and couples PatentFlow to
  Marksoft's internal schema. The Web API is the sanctioned interface.

- **Browser extension running in the customer's Marksoft browser.**
  Rejected: fragile, depends on Marksoft's UI staying stable, and
  browser extensions are a security surface that IT departments resist.

## Consequences

**Easier:**
- The customer's network stays closed — no inbound ports, no VPN setup.
  The connector is the only new thing running on their machine.
- Matter matching becomes deterministic: ETEBS `DOSYA_NO` is checked
  against the Marksoft matter cache before creating a new matter.
- The connector can later support Marksoft write-back (if Marksoft
  exposes write endpoints) by adding a push path alongside the poll
  path — the architecture doesn't change.

**Harder:**
- A new deployable artifact (the connector) that runs outside the VPS.
  It needs its own distribution, installation, and update mechanism.
  The customer's IT must install and maintain it.
- The matter cache can go stale if the connector stops running.
  PatentFlow must handle cache misses gracefully (treat as "unmatched"
  rather than "no match exists").
- Per-firm API key management: the VPS must issue and revoke keys, and
  the connector must store them securely on the customer's machine.

**Locked in:**
- The outbound-HTTPS connector pattern. Moving to a different transport
  (e.g. WebSocket, message queue) requires replacing the connector, but
  the VPS-side API stays the same.

## Revisit trigger

- Marksoft exposes a public/cloud API (not localhost) → the connector
  is no longer needed; the VPS can call Marksoft directly.
- A second customer firm needs Marksoft integration with a different
  Marksoft API version or configuration → the connector may need
  per-firm configuration beyond the API key.
- Marksoft approves a write API → extend the connector to push
  movements/documents back to Marksoft, which may change the sync
  direction and frequency.
