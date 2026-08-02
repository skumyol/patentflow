# System Overview

Status: Draft  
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
