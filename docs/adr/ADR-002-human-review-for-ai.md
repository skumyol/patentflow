# ADR-002: AI Outputs Require Human Review

Date: 2026-07-18  
Status: Proposed

## Context

Patent/legal workflows are high-risk. AI can assist drafting and summarization but may hallucinate or misinterpret deadlines/documents.

## Decision

All AI-generated legal/client outputs must be saved as drafts and require human review before final export or client sharing.

## Consequences

Positive:

- Reduces legal/compliance risk.
- Builds user trust.
- Creates auditable workflow.

Negative:

- Adds one review step.
- Fully automatic workflows are out of scope.

## Alternatives considered

- Auto-generate and send.
- Allow admin to disable review.
