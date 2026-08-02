# Backend Service Boundaries

## Monolith first

Start as a modular monolith.

Reason:

- Faster MVP.
- Easier data integrity.
- Lower DevOps overhead.
- Workflows are tightly related.

## Internal modules

- AuthService
- WorkspaceService
- MatterService
- DocumentService
- DeadlineService
- AIService
- AuditService
- NotificationService
- ImportService
- ClientPortalService

## Extract later if needed

- Document processing workers
- AI orchestration
- Notification delivery
- Reporting/analytics
