# PatentFlow TR

AI-first patent operations workspace for Turkish IP professionals.

This repository is a **spec-driven development scaffold**. It is designed for a software team to build from requirements, acceptance criteria, data contracts, AI prompt contracts, security principles, and testable module specifications before writing production code.

## Product thesis

Turkish IP teams already use operational systems such as Marksoft for case files, deadlines, reporting, documents, accounting, and client data. The opportunity is not to rebuild every legacy module at once. The opportunity is to create a faster, clearer, browser-based **AI companion workspace** that helps patent operations specialists:

- understand case status quickly;
- extract deadlines and action items from official letters;
- draft Turkish and English legal/client communications;
- maintain matter-level auditability;
- prepare client-ready updates;
- reduce copy-paste work between Marksoft, EPATS, email, and internal documents.

## MVP definition

The MVP is:

> Patent Operations + AI Drafting Workspace

It includes:

1. Firm workspace and user roles
2. Patent matter cockpit
3. Document upload and official-letter parser
4. Deadline and reminder engine
5. AI Draft Studio for petitions, client emails, summaries, and translations
6. CSV/manual import from Marksoft exports
7. Audit log, review state, and human approval workflow

It deliberately excludes:

- full replacement of Marksoft accounting;
- direct EPATS automation unless official access and legal permission are confirmed;
- full prior-art search platform unless licensed patent data and budget are secured;
- unsupervised legal decision-making.

## Repository map

```text
.
├── README.md
├── SPEC_DRIVEN_DEVELOPMENT.md
├── ROADMAP.md
├── TODO.md
├── docs/
├── research/
├── specs/
├── prototypes/
├── engineering/
├── adr/
├── backlog/
└── .github/
```

## How to work with this repo

1. Start with `docs/product_brief.md`.
2. Read `SPEC_DRIVEN_DEVELOPMENT.md`.
3. Choose one module from `specs/modules/`.
4. Fill every `TBD` before implementation.
5. Convert acceptance criteria into tests.
6. Create an ADR in `adr/` for every major architecture decision.
7. Only then create implementation tickets.

## Development principle

Every feature must have:

- a user problem;
- an owner role;
- data inputs and outputs;
- UI states;
- API contract;
- acceptance criteria;
- failure modes;
- audit requirements;
- security/privacy implications;
- AI behavior contract where relevant.

## Non-legal-advice constraint

This product assists legal and patent professionals. It must not present AI output as legal advice or official filing confirmation. All AI-generated petitions, deadline suggestions, and interpretations require human review.
