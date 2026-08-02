# User Roles

Status: Draft

## Internal roles

### Firm Admin

Can manage firm settings, users, templates, integrations, data retention, and billing.

### Partner / Senior Attorney

Can approve legal drafts, override deadlines, export final documents, and see all matters.

### Patent Attorney / Agent

Can manage assigned matters, draft petitions, approve paralegal drafts if configured, and communicate with clients.

### Patent Operations Specialist

Primary MVP user. Can manage matter data, upload documents, extract deadlines, generate drafts, create tasks, and prepare client updates.

### Paralegal / Assistant

Can create and update matters, upload documents, prepare drafts, but may require approval for final export.

### Accounting/Admin

Can see fee-related tasks and payment states but not privileged legal notes unless granted.

## External roles

### Client Admin

Can view portfolio status, approved documents, action requests, and deadlines shared with them.

### Client Viewer

Can only view limited approved information.

### External Counsel

Optional later role for shared matters.

## Permission principles

- Least privilege by default.
- Matter-level access control.
- Client portal exposes only explicitly approved fields/documents.
- AI context should only include documents the current user has permission to access.
- Every export and deadline override should be audited.
