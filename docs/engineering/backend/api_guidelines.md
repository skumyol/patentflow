# Backend API Guidelines

## Principles

- Keep APIs matter-centric.
- Check permissions on every request.
- Emit audit events for sensitive mutations.
- Use typed request/response schemas.
- Return safe error messages.
- Do not expose internal IDs to client portal users unless required.
- Use pagination for lists.

## Suggested stack

Option A: Python FastAPI  
Option B: Node.js NestJS

## Endpoint groups

- `/auth`
- `/workspaces`
- `/clients`
- `/matters`
- `/documents`
- `/deadlines`
- `/ai/drafts`
- `/templates`
- `/imports`
- `/reports`
- `/client-portal`

## Error format

```json
{
  "error_code": "VALIDATION_ERROR",
  "message": "Please check the highlighted fields.",
  "details": {},
  "request_id": "uuid"
}
```
