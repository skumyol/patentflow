# 0000 — Record architecture decisions

Status: Accepted

## Context

Tasks in this repo get assigned to people (or agents) who weren't in the room
when a technology or pattern was chosen. Without a written record, they either
re-litigate settled decisions or silently work around them, and both waste
time. This is especially costly with juniors: they can't yet tell "this looks
wrong but was a deliberate tradeoff" from "this is actually a bug."

## Decision

We use lightweight ADRs (`docs/adr/NNNN-title.md`) for any decision that's
expensive to reverse or spans more than one PR — external providers, storage/
queue/deployment choices, cross-cutting security patterns. Format in
[`template.md`](template.md).

## Alternatives considered

- No formal record, just Slack/commit messages — rejected: not discoverable
  by someone new to the repo, and doesn't force a revisit trigger to be
  stated.
- Full RFC process with sign-off rounds — rejected: too heavy for a team this
  size right now.

## Consequences

Every non-trivial decision has a place to look before asking "why is it built
this way." Adds a small amount of writing overhead per decision.

## Revisit trigger

N/A — this is the process itself.
