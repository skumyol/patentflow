# 002 — Document/PatentFile CRUD + Storage interface

Status: Approved

## Problem

Firms need to create patent-file records and upload correspondence
documents against them, stored somewhere swappable (local disk now, S3
later) without a rewrite at that swap point.

## Non-goals

- S3 implementation itself — interface only; local disk is the only
  implementation until the deployment ADR's revisit trigger fires.
- Antivirus scanning integration — flagged as a real gap in the hardened
  architecture doc, but wiring an actual scanner is follow-up work, not MVP.
  Type/size validation ships now; scanning doesn't block this spec.
- Document versioning UI, soft-delete/restore UX.

## Interface / contract

```python
class Storage(ABC):
    def save(self, key: str, data: bytes) -> None: ...
    def get(self, key: str) -> bytes: ...
    def delete(self, key: str) -> None: ...

class LocalDiskStorage(Storage):
    def __init__(self, root: Path): ...
```

- `POST /files` `{application_no, title, ...}` → creates `patent_files` row
  scoped to the caller's `firm_id`.
- `GET /files`, `GET /files/{id}`, `PATCH /files/{id}` — firm-scoped via RLS.
- `POST /files/{id}/documents` (multipart) → validates `content-type` in
  `{application/pdf, image/png, image/jpeg}` and size ≤ 20MB (413 otherwise),
  saves bytes via `Storage.save` under a generated key, creates a `documents`
  row with `processed_status='pending'`, enqueues `process_document_ocr`.
- Storage root path and allowed types/size come from settings
  (`app/core/settings.py`), not hardcoded.

## Acceptance criteria

- [ ] Disallowed content-type or oversized upload is rejected before
      anything is written to disk or the DB
- [ ] Valid upload creates a `documents` row and enqueues the OCR task
- [ ] A user from firm A gets 404 (not another firm's data, not a 403 that
      confirms the record exists) for firm B's `patent_files`/`documents`
- [ ] `LocalDiskStorage` round-trips save→get→delete correctly

## Test plan

`tests/unit/test_documents.py`: upload accepted/rejected cases (bad type,
oversized). `tests/integration/test_tenant_isolation.py`: **the RLS proof** —
create two firms/users, firm A's token attempting to read/list firm B's
`patent_files`/`documents` must come back empty/404, not the data. This test
is the actual verification that ADR-0004 holds, not just a doc claim.

## New dependencies / infra

None beyond `python-multipart` (already added in 001-auth.md).

## Open questions

None currently.
