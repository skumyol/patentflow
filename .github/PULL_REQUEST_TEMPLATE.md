## Spec

Link to the spec this PR implements: `docs/specs/____.md`

(No spec link → this PR isn't ready. Write the spec first.)

## What changed and why

<!-- One or two sentences. The spec covers the "what should happen"; this is
just "what I touched". -->

## Deviations from the spec

<!-- "None" is a valid answer. If you deviated, say what and why, and link the
spec update — don't let a silent divergence hide in the diff. -->

## Checklist

- [ ] Matches the spec's interface/contract section
- [ ] Tests added for any new branch/parser/auth/money-path logic
- [ ] New dependency or infra choice? → linked ADR: `docs/adr/____.md` (or N/A)
- [ ] No secrets/`.env`/credentials in this diff
- [ ] Lint/type-check passes
- [ ] Any tenant-scoped query touched is filtered by `firm_id`
