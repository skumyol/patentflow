# Spec-Driven Development Method

This repository treats specifications as the source of truth.

## Why spec-driven development

Patent and IP operations are high-risk workflows. A missed deadline, incorrect applicant name, wrong reference number, or unreviewed AI output can create legal and commercial damage. The product must therefore be designed around traceability, reviewability, and testability.

## Spec hierarchy

```text
Product Vision
  → System Specification
    → Module Specification
      → Feature Specification
        → API Contract
          → Data Model
            → Acceptance Tests
              → Implementation Tasks
```

## Definition of Ready

A feature is ready for engineering only when the following are complete:

- User role and workflow are defined.
- Data model is specified.
- API contract is drafted.
- UI states are described.
- Acceptance criteria are written in testable language.
- Error states and fallback behavior are defined.
- Audit requirements are listed.
- Security/privacy implications are assessed.
- AI prompt contract exists if the feature uses AI.

## Definition of Done

A feature is done only when:

- All acceptance tests pass.
- Unit and integration tests exist.
- Audit events are emitted.
- Permission checks are tested.
- AI outputs are source-linked and reviewable.
- Empty, loading, error, and permission-denied states exist.
- Documentation is updated.
- Open risks are either resolved or logged in `quality_risks.md`.

## Spec status labels

Use these labels at the top of every spec:

- `Draft`
- `Ready for Review`
- `Approved for Build`
- `In Build`
- `Implemented`
- `Deprecated`

## Traceability IDs

Use stable IDs:

- `SYS-###` for system requirements
- `MOD-###` for module requirements
- `FEAT-###` for feature requirements
- `API-###` for API contracts
- `DATA-###` for data model entities
- `AI-###` for AI prompt contracts
- `TEST-###` for acceptance tests

Example:

```text
FEAT-DEADLINE-001: Extract deadline from uploaded TÜRKPATENT letter
API-DEADLINE-001: POST /documents/{document_id}/extract-deadlines
TEST-DEADLINE-001: Should flag low-confidence deadline extraction for human review
```

## ADR rule

Create an Architecture Decision Record when the team decides:

- cloud vs private deployment;
- LLM provider or private model;
- vector database;
- document storage location;
- OCR provider;
- Turkish legal deadline rule handling;
- Marksoft integration strategy;
- EPATS integration strategy;
- tenancy/security model.
