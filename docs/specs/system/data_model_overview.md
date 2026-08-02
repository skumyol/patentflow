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
