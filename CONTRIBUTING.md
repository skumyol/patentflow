# Contributing

This workflow assumes the person picking up a task (human junior or agent)
was **not** in the room for any prior discussion. Everything they need has to
be in the spec/ADR, not in someone's memory.

## Workflow

1. **Pick or write the spec.** Every task maps to a file in `docs/specs/`. If
   none exists, copy `docs/specs/template.md`, fill it in, and get it approved
   before writing any code. A task with no spec is not ready to assign.
2. **Branch:** `feature/<spec-id>-short-name` or `fix/<spec-id>-short-name`.
3. **Implement against the spec's interface/contract section exactly.** If you
   need to deviate, update the spec first and get re-approval — don't ship a
   silent divergence.
4. **New dependency or infra change?** Write an ADR first
   (`docs/adr/template.md`). No exceptions — this is how we stop a fallback
   OCR provider or a new queue library from appearing in a diff with zero
   context.
5. **Tests are part of the task, not a follow-up.** The spec's "Test plan"
   section says what must be covered. If it's a branch, a parser, or touches
   auth/money, it needs a runnable test — no PR merges on "I checked it
   manually" alone.
6. **Open the PR** using the template — it will refuse to let you skip the
   spec link and the test checklist.

## PR checklist (also enforced by the PR template)

- [ ] Links the spec this implements
- [ ] Matches the spec's interface — any deviation is called out explicitly
      in the PR description with the spec update that accompanies it
- [ ] Tests included for new branches/parsers/auth/money paths
- [ ] No new dependency/service without a linked ADR
- [ ] No secrets, `.env` files, or credentials in the diff
- [ ] Lint/type-check passes (once the backend/frontend tooling exists —
      wired the moment the first spec lands, not deferred)

## When you're not sure

If the spec is ambiguous about a behavior, don't guess and don't pick "safest
looking" silently — leave a comment in the PR flagging exactly what's
ambiguous and what you assumed. A wrong assumption that's visible is a five
minute fix in review; a wrong assumption that's invisible is a production bug.
