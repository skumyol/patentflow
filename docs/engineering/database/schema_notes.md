# Database Schema Notes

## Recommended database

PostgreSQL.

## Naming conventions

- snake_case table and column names
- UUID primary keys
- `created_at`, `created_by`, `updated_at`, `updated_by`
- soft delete with `deleted_at` where needed

## Required tables

- workspaces
- users
- workspace_users
- roles
- permissions
- clients
- matters
- patent_matter_details
- documents
- document_versions
- document_chunks
- extracted_facts
- deadlines
- tasks
- ai_drafts
- ai_prompt_runs
- reviews
- templates
- audit_events
- import_batches
- notifications
- client_portal_access

## Indexes

- matters(workspace_id, client_id)
- matters(workspace_id, official_application_number)
- deadlines(workspace_id, due_date, status)
- documents(matter_id)
- audit_events(workspace_id, target_type, target_id)
- ai_drafts(matter_id, status)
