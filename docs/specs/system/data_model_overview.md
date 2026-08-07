# Data Model Overview

Status: Draft  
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

## Implementation status (2026-08-02)

Implemented in `app/db.py`: Workspace, User, Client, Matter (with patent details flattened
in), MatterAccess, Document, ExtractedFact, Deadline, Task, Template, AIDraft, AIPromptRun,
AuditEvent, ImportBatch, ClientPortalAccess.

Deliberately deferred, with the reason:

| Entity | Why not yet |
|---|---|
| `Role`, `Permission` | Roles are a static map in `app/auth.py`; a table would add joins and a migration path for a set that changes at release cadence, not at runtime |
| `PatentMatterDetails` | Flattened into `matters` — the detail side is neither optional nor large |
| `DocumentVersion`, `DocumentChunk` | Versioning is Phase 2; chunking only becomes meaningful with the vector store |
| `Review` | A review decision is `status` + `reviewed_by` + `reviewed_at` + `review_note` on the draft, plus an audit event |
| `Notification` | Reminder delivery has no transport yet — the schedule exists, the sending does not |

Every implemented entity carries `created_at`, `created_by`, `updated_at`, `updated_by`, and
`deleted_at` where soft delete applies, as specified above.
