# NNN — Title

Status: Draft | Approved | In progress | Done

## Problem

What's broken or missing, in one or two sentences. Not the solution yet.

## Non-goals

What this spec explicitly does **not** cover, even if related. This is the
main guard against scope creep — if it's not listed as in-scope below, it
doesn't get built as part of this task, full stop.

## Interface / contract

The actual shape of what gets built, decided **before** implementation:
- Function/endpoint signatures (names, params, return types)
- DB schema changes (new tables/columns, and which existing tables this
  reads or writes)
- For any tenant-scoped table: confirm it's covered by RLS
  ([ADR-0004](../adr/0004-tenant-isolation-row-level-security.md)) — don't
  add a new tenant-scoped table without extending the policy.

Whoever implements this should be able to write against this section without
guessing at names or shapes.

## Acceptance criteria

Checkable by someone who didn't write the code:

- [ ] ...
- [ ] ...

## Test plan

What automated test(s) prove the acceptance criteria hold. If this touches a
branch, a parser, or an auth/money path, name the specific test(s) — "tests
added" is not a test plan.

## New dependencies / infra

None, or: link the ADR that justifies it
(`docs/adr/NNNN-....md`). A new library/service with no ADR is a blocker on
this spec, not a detail to sort out during review.

## Open questions

Anything ambiguous that needs an answer before or during implementation.
Better listed here than silently assumed.
