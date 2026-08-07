# Future Feature: Claim Comparison

Status: Future / Not MVP
Feature ID: FEAT-INTEL-002

> Ported from the archived spec repo
> (`specs/modules/09_future_patent_intelligence/claim_comparison.md`).
> Deferred to Phase 6 (patent intelligence). Not a build spec — see prerequisites in
> `prior_art_search.md`.

## User story

As a patent attorney, I want to compare claim elements against a cited prior-art document, so that I can prepare a response outline faster.

## Inputs

- Claim text
- Prior-art document text
- User-selected claim
- Optional technical notes

## Output

| Claim element | Prior-art reference | Similarity | Notes | Argument opportunity |
|---|---|---|---|---|

## AI constraints

- Must show source snippets.
- Must separate exact disclosure from inferred similarity.
- Must flag low-confidence comparisons.
- Must not state legal conclusion as final.

## Acceptance criteria

- Given claim and prior art, system returns structured element-by-element table.
- Given no support in prior art, system marks "not found" rather than inventing.
- Given source text is unclear, system marks low confidence.
