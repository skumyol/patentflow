# Data Model Overview

Status: Living document  
Spec ID: SYS-DATA-001

## Core entities

```text
Workspace
User
Role
Permission
Client
Matter
PatentMatterDetails
Document
DocumentVersion
DocumentChunk
ExtractedFact
Deadline
Task
AIDraft
AIPromptRun
Review
Template
AuditEvent
ImportBatch
Notification
ClientPortalAccess
```

## Entity relationships

```text
Workspace 1--N Users
Workspace 1--N Clients
Client 1--N Matters
Matter 1--1 PatentMatterDetails
Matter 1--N Documents
Matter 1--N Deadlines
Matter 1--N Tasks
Matter 1--N AIDrafts
Document 1--N DocumentVersions
Document 1--N ExtractedFacts
AIDraft 1--N Reviews
Every sensitive entity 1--N AuditEvents
```

## Core identifiers

- `workspace_id`
- `client_id`
- `matter_id`
- `document_id`
- `deadline_id`
- `task_id`
- `ai_draft_id`
- `audit_event_id`

## Timestamp fields

Every main entity should include:

- `created_at`
- `created_by`
- `updated_at`
- `updated_by`
- `deleted_at` where soft delete applies

## Patent matter fields

- internal reference
- official application number
- client reference
- title
- invention title Turkish
- invention title English
- type
- jurisdiction
- filing date
- priority date
- publication date
- grant date
- current stage
- current status
- responsible attorney
- responsible operations specialist
- next action
- risk level

---

## Implementation status (2026-08-10)

Implemented in `app/models.py`: Firm, User, PatentFile, Document, Deadline,
AIDraft, AuditEvent, Email, EtebsDownload, FirmSmtpSettings, FirmSmsSettings,
SmsMessage, MarksoftMatter, DeadlineRuleConfig, AnnuityPayment, FeeScheduleEntry,
EpatsChecklist, EpatsChecklistItem, PatentCorpus, PriorArtSearch, PriorArtResult,
ClassificationSuggestion, UserFeedback.

All tenant-scoped tables carry `firm_id` and are protected by Postgres RLS
(ADR-0004). Every entity has `created_at` and `updated_at`.

Deliberately deferred, with the reason:

| Entity | Why not yet |
|---|---|
| `Role`, `Permission` | Roles are a static enum (`staff`/`client`/`admin`) in `app/security.py`; a table would add joins for a set that changes at release cadence, not at runtime |
| `PatentMatterDetails` | Flattened into `patent_files` — the detail side is neither optional nor large |
| `DocumentVersion`, `DocumentChunk` | Versioning is Phase 2; chunking only becomes meaningful with a document-level vector store |
| `Review` | A review decision is `status` + `reviewed_by` + `reviewed_at` on the draft, plus an audit event |
| `Notification` | In-app urgency alerts (spec 022) and email/SMS reminders (spec 020/021) are built; a unified notification entity is not |
