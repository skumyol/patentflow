# Specs

A spec is what gets handed to whoever implements a feature — junior dev or
agent — instead of a verbal explanation. If it's not written down here, it
doesn't exist as far as assignment goes.

## Rules

- **One file per feature or task**, `NNN-short-name.md`, using
  [`template.md`](template.md).
- **Approved before implementation starts.** "I'll figure it out while
  coding" is how scope drifts and interfaces end up inconsistent across
  features written by different people.
- **The interface/contract section is the actual contract.** If
  implementation reveals it's wrong, the spec gets updated and re-approved —
  the code doesn't just quietly diverge from it.
- **Acceptance criteria must be checkable by someone who didn't write the
  code** — a reviewer or a test, not "trust me, I ran it."
- **State non-goals explicitly.** This is the main defense against a junior
  (or an agent) over-building: if the spec doesn't ask for it, it doesn't
  get built, and "doesn't get built" should be written down, not implied.

## What happens without a spec

Don't start. If you were asked to build something with no spec, write the
spec first and get it approved — that's the task, not a delay to the task.
