# ADR-003: CSV Import Before Direct Marksoft Integration

Date: 2026-07-18  
Status: Proposed

## Context

The client uses Marksoft, but direct API/database access, licensing, and technical feasibility are unknown.

## Decision

MVP will support CSV/Excel import/export first. Direct Marksoft integration remains a research item.

## Consequences

Positive:

- Avoids dependency on unknown private system.
- Allows MVP validation quickly.
- Reduces legal/support risk.

Negative:

- Requires manual export/import at first.
- Data sync is not real-time.

## Alternatives considered

- Direct database connection.
- RPA automation.
- Marksoft replacement from day one.
