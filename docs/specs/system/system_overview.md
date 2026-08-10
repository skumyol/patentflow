# System Overview

Status: Living document  
Owner: Software Architect  
Spec ID: SYS-001

## System purpose

PatentFlow TR is a multi-tenant web application for Turkish patent operations and AI-assisted IP drafting.

## Core objects

- Firm workspace
- User
- Role / permission
- Client
- Matter
- Patent application
- Document
- Deadline
- Task
- AI draft
- Review decision
- Audit event
- Template
- Integration import batch

## Core workflow

```text
Import/Create Matter
  → Upload Documents
    → Extract Key Data / Deadline Candidates
      → Human Review
        → Create Tasks / Deadlines
          → Generate AI Draft
            → Human Edit & Approve
              → Export / Send / Share with Client
                → Audit Trail Updated
```

## System boundaries

### In system

- Matter tracking
- Deadline tracking
- Document storage
- AI drafting
- Human review
- Client updates
- Audit trail
- CSV/manual imports
- Calendar/email integrations

### Outside system, MVP

- Official filing through EPATS
- Accounting ledger
- Full annuity payment processing
- Full patent search database
- Legal decision automation

## Success metrics

- Time to summarize official letter
- Time to draft client update
- Reduction in missed or unclear deadline tasks
- Percentage of AI drafts accepted after human edit
- User adoption: matters touched per day
- Client status-question reduction

---

## Implementation status (2026-08-10)

The core workflow above is implemented end to end: import or create a matter → upload a
document → extract candidate facts → human review → create deadlines and drafts → human
approval → export or share → audit trail. 34 feature specs are implemented across 19
backend routers and 11 frontend pages. See `ROADMAP.md` for the full list.

The reports dashboard (spec 018) and portfolio analytics (spec 032) are built, providing
firm-wide operational metrics. Time-to-summarise, time-to-draft, adoption, and
client-question reduction still need instrumentation that is not yet collected.
