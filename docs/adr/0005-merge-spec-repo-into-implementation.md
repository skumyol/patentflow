# 0005 — Merge spec repo into the implementation repo

Status: Accepted

## Context

Two repositories had grown up around the same product:

- `patentflow-tr-spec-driven-repo` — the specification repo. Pre-code:
  system specs, per-module specs (`specs/modules/01–09_*`), ADRs
  (`ADR-001..003`), engineering/research/backlog/prototypes, the reference
  website HTML, ROADMAP/TODO. Never a git repo.
- `patentflow` — the implementation repo. Actual `backend/` + `frontend/`
  code, plus its own distilled feature specs (`docs/specs/001–007`) and its
  own ADRs (`0000–0004`).

The split was intentional (spec repo = what/why, impl repo = how), but it
caused two concrete problems:

1. **Drift.** The spec repo's module specs and the impl repo's feature
   specs describe overlapping features at different granularities, with no
   link keeping them aligned. Whichever a junior (or agent) reads first
   becomes the de-facto truth.
2. **Missing context in the impl repo.** The reference website design
   language lived only in the spec repo, so the frontend shipped unbranded
   (spec 008 exists to fix that, but only after the design source was
   located in the other repo).

Keeping two repos for a pre-MVP, single-team product is overhead with no
payoff: no separate access control, no separate release cadence, no
independent consumers. One repo with a clear `docs/` layout serves the same
"spec is source of truth" goal without the sync burden.

## Decision

Fold the spec repo into the implementation repo under `docs/`, keeping
both spec layers (impl's flat feature specs and the spec repo's per-module
specs) side by side. Copy, don't move, so the spec repo stays on disk as
an accidental backup until the migration is verified.

Target layout:

```
docs/
  specs/
    01-foundation/   02-matters/   03-documents/   04-deadlines/
    05-ai-drafts/    06-frontend/                  # one file per feature, NNN-name.md
    system/                                  # cross-cutting (architecture, security, governance)
    README.md  template.md
  adr/
    0000–0004-*.md                         # impl's ADRs (unchanged)
    ADR-001..003-*.md                       # from spec repo, names kept as-is
  product/                                 # spec repo's docs/ (product_brief, user_roles, glossary, …)
  engineering/  research/  prototypes/  backlog/   # from spec repo, wholesale
  design/                                  # the two reference HTML files + Marksoft PDF
  SPEC_DRIVEN_DEVELOPMENT.md  TREE.md  repo_manifest.json
architecture/  solid-guide.md              # impl's, unchanged
```

Specs use a single layer: one file per feature (`NNN-name.md`, per
`docs/specs/template.md`), grouped into module subfolders. The spec repo's
multi-file-per-module structure (`module.spec.md`, `api_contract.md`,
`data_model.md`, `acceptance_tests.md`, …) was **not** kept — it was the
pre-code design layer that the approved feature specs distilled from, and
keeping both was the duality this merge exists to eliminate. The original
`patentflow-tr-spec-driven-repo` directory remains on disk as the archive
of that fuller design detail.

Repo root keeps impl's `README.md`; gains `ROADMAP.md` and `TODO.md` from
the spec repo. Spec repo's root `README.md` → `docs/product/README.md`.

ADR numbering: impl uses `NNNN-` (0000–0004); the spec repo's ADRs keep
their `ADR-NNN-` names. Two conventions coexist in `docs/adr/` — acceptable
because the prefixes are visually distinct and the spec-repo ADRs are
clearly labelled as imports.

## Alternatives considered

- **Keep two repos, add a sync script / submodule.** Rejected: submodules
  add friction for every contributor; a sync script is a thing to forget
  and defeats the purpose. No independent consumers justify the split.
- **Keep both spec layers side by side (feature specs + module specs).**
  Rejected: this is the duality the merge exists to remove. Two layers
  describing the same features at different granularities drift, and a
  junior (or agent) reading whichever they find first gets a de-facto truth
  nobody intended.
- **Module specs win, flat feature specs folded in.** Rejected: the code
  was built against the flat feature specs (001–008), and they match the
  repo's stated one-file-per-feature workflow. The module specs are richer
  but pre-code and don't reflect what shipped.
- **Renumber spec repo's ADR-001..003 to 0005..0007.** Rejected at decision
  time: keeps the spec-repo ADRs traceable to their origin. Two naming
  schemes in one dir is a minor cost vs. losing provenance.

## Consequences

- Easier: one repo to clone, one place to search, design assets reachable
  from the code that implements them. Spec 008 references
  `docs/design/patentflow_tr_reference_website.html` directly. One spec
  layer — no "which spec do I read" question.
- Harder: `docs/` is larger and has two ADR naming conventions (`NNNN-`
  and `ADR-NNN-`). Mitigated by the index in `docs/adr/README.md`
  labelling which ADRs came from where.
- Locks in: the spec repo is no longer canonical. Any future spec work
  happens in `patentflow/docs/`. The old `patentflow-tr-spec-driven-repo`
  directory is stale on disk and should not be edited; it survives only
  as an archive of the fuller pre-code module design detail that the
  feature specs distilled from.
- The fuller module-level design (data models, API contracts, acceptance
  tests per module) no longer lives in this repo — only the distilled
  feature specs do. If a feature spec's interface section is too thin,
  the module detail can be recovered from the archived spec repo and
  folded into the feature spec.

## Revisit trigger

A second team or external consumer needs the specs without the code
(e.g. a vendor review, an open-source spec release), or a feature spec's
interface section proves too thin and the archived module detail needs to
be promoted back into the repo.
