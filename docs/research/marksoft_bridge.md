# Marksoft Bridge

Status: Research
Feature ID: FEAT-INT-MARKSOFT-001

> Ported from the archived spec repo (`specs/modules/08_integrations/marksoft_bridge.md`).
> This is a research item, not a build spec. The MVP ships without it (ADR-003
> chose CSV import as the stopgap).

## Goal

Allow PatentFlow TR to complement Marksoft without requiring full replacement.

## MVP approach

CSV/Excel import and export. (Implemented for CSV — spec 015.)

## Potential later approaches

### Read-only database connector

Only if client and Marksoft licensing/technical terms permit.

### API connector

Only if Marksoft provides an approved API.

### Secure file-sync connector

Scheduled export/import from Marksoft reports.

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

## Risks

- Marksoft data model unknown.
- Host-IP installation implies private environment.
- Direct DB access may violate license/support terms.
- Data sync conflicts.

## Open questions for Mert/client

1. Can Marksoft export matter lists to CSV/XLSX?
2. Can it export deadline data?
3. Can it export documents or document paths?
4. Does Marksoft have an API?
5. Is database access permitted?
6. What version do they use?
7. Can screenshots of core screens be shared?
