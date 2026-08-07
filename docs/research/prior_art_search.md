# Future Feature: Prior-Art Search Assistant

Status: Future / Not MVP
Feature ID: FEAT-INTEL-001

> Ported from the archived spec repo
> (`specs/modules/09_future_patent_intelligence/prior_art_search.md`).
> Deferred to Phase 6 (patent intelligence). Not a build spec — prerequisites below must be met
> before any feature spec is written.

## Purpose

Assist patent professionals with early-stage prior-art discovery and invention understanding.

## Important caution

Patent search is specialized and cannot be treated as generic web search. Results must be positioned as research assistance, not legal completeness.

## Inputs

- Invention disclosure
- Claims
- Description
- Keywords
- Technical field
- Inventor notes
- Jurisdictions/databases to search

## Outputs

- Expanded keywords
- Suggested IPC/CPC classes
- Similar document list
- Feature comparison table
- Novelty risk summary
- Search strategy log
- Client-ready preliminary report

## Dependencies

- Licensed patent data or approved search API
- Multilingual search
- Citation management
- Human review

## Out of scope

- Guarantee of patentability
- Final FTO opinion
- Legal conclusion without attorney review

## Prerequisites before a feature spec is written

- A licensed patent corpus with agreed coverage and cost.
- The vector-store decision deferred in `specs/system/architecture.md`.
- Confirmation that prior-art output will carry the same human-review gate
  as the AI drafts module (ADR-002).
