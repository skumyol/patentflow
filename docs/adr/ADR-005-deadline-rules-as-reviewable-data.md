# ADR-005: Deadline Rules Are Reviewable Data, and Unverified Rules Force Review

Date: 2026-08-02
Status: Accepted

> Imported from the spec repo. This decision governs the deadline extraction
> engine in spec 004 (`docs/specs/04-deadlines/004-extraction-deadlines.md`).

## Context

A wrong deadline is the highest-consequence failure this product can produce. Turkish
statutory offsets have not yet been verified by a qualified IP attorney
(`research/legal_research_backlog.md`), but the MVP needs a deadline engine to be useful at
all.

## Decision

1. Rules live as data (`app/deadlines.py: RULES`), not as branching code, so an attorney can
   read and correct them without reading Python.
2. Every rule carries a `legal_source`. When it is `null` the rule is unverified, and every
   deadline it produces is created with `status = needs_review` regardless of confidence.
3. All five rules ship unverified. The engine is deliberately useful-but-distrusted until
   the legal review lands.
4. A calculated date can only be changed with the `deadline.override` permission plus a
   written reason; the previous date is preserved and the change is audited.

## Consequences

Positive:

- The product cannot silently present an unverified legal deadline as authoritative.
- Legal review becomes a data edit, not a code change and deploy.
- Every deadline shows its rule, basis date, offset, and confidence, so a reviewer can
  check the arithmetic rather than trusting it.

Negative:

- Until the review lands, every suggested deadline lands in the review queue, so the
  engine saves typing rather than saving judgement.
- Complex conditional rules (fee-dependent extensions, restoration periods) do not fit the
  flat offset shape and will need a richer structure.

## Alternatives considered

- **Ship no deadline engine until the rules are verified.** Rejected: manual entry is
  supported anyway, and the explainability scaffolding is what the review needs to run
  against.
- **Ship rules as verified with a disclaimer.** Rejected outright — a disclaimer is not a
  control.

## Revisit trigger

A qualified IP attorney signs off on the rule set, or a rule is found to be
wrong in practice. Either event moves `legal_source` from `null` to a
citation and lifts the forced-review gate for that rule.
