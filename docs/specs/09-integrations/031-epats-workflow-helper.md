# 031 — EPATS workflow helper

Status: Done

## Problem

When a matter requires an EPATS action (search request, examination
request, annuity payment, response to office action, etc.), the operator
must manually track what documents to prepare, what steps to complete in
EPATS, and record that the action was filed. Today this is done on paper
or in a separate spreadsheet — disconnected from the matter. The
research doc (`docs/research/epats_helper.md`) defines this as
preparation/tracking only: PatentFlow does NOT file anything in EPATS,
does NOT log in, does NOT automate submission. The operator completes
the action in EPATS manually and records confirmation in PatentFlow.

## Non-goals

- **No automatic EPATS login.** ADR-0013 (human-initiated e-imza) is
  still Proposed and blocked on attorney confirmation.
- **No automatic submission.** PatentFlow prepares and tracks; the human
  files in EPATS.
- **No scraping or browser automation.**
- **No claiming official status updates.** The user manually confirms;
  PatentFlow records the confirmation, not the official status.
- **No integration with EPATS API for filing.** The ETEBS web service
  API (spec 019) is for tebliğ retrieval only, not filing.

## Interface / contract

### New table: `epats_checklists` (tenant-scoped, RLS)

```python
class EpatsChecklist(Base):
    __tablename__ = "epats_checklists"

    id: Mapped[uuid.UUID] = _uuid_pk()
    firm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("firms.id"), nullable=False
    )
    file_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("patent_files.id", ondelete="CASCADE"),
        nullable=False,
    )
    action_type: Mapped[str] = mapped_column(String(50), nullable=False)
    # e.g. "search_request", "examination_request", "annuity_payment",
    # "response_to_oa", "divisional", "pct_national_phase"
    title: Mapped[str] = mapped_column(Text, nullable=False)
    # Human-readable title, e.g. "Araştırma raporu talebi"
    status: Mapped[str] = mapped_column(
        String(20), default="preparing", server_default="preparing"
    )
    # preparing | filed | cancelled
    filed_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    filed_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id")
    )
    receipt_document_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id")
    )
    # Link to the uploaded receipt document (optional)
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
```

### New table: `epats_checklist_items` (tenant-scoped, RLS)

```python
class EpatsChecklistItem(Base):
    __tablename__ = "epats_checklist_items"

    id: Mapped[uuid.UUID] = _uuid_pk()
    firm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("firms.id"), nullable=False
    )
    checklist_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("epats_checklists.id", ondelete="CASCADE"),
        nullable=False,
    )
    label: Mapped[str] = mapped_column(Text, nullable=False)
    # e.g. "Vekaletname", "Başvuru formu", "Ücret ödendi"
    is_checked: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false"
    )
    checked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
```

### Checklist templates

Default item templates per action type, hardcoded in Python (not a DB
table — these are static reference data):

```python
CHECKLIST_TEMPLATES = {
    "search_request": [
        "Vekaletname (yetki belgesi)",
        "Araştırma talep dilekçesi",
        "Ücret ödendi (EPATS)",
        "Başvuru numarası doğrulandı",
    ],
    "examination_request": [
        "Vekaletname",
        "İnceleme talep dilekçesi",
        "Araştırma raporu alındı",
        "Ücret ödendi (EPATS)",
    ],
    "annuity_payment": [
        "Yıllık ücret tutarı doğrulandı",
        "Ödeme yapıldı (EPATS)",
        "Dekar alındı",
    ],
    "response_to_oa": [
        "Tebliğ tarihi doğrulandı",
        "Süre hesaplandı (3 ay)",
        "Cevap dilekçesi hazırlandı",
        "İstem değişiklikleri (varsa)",
        "Ücret ödendi (EPATS)",
        "Cevap EPATS'a yüklendi",
    ],
    "divisional": [
        "Ana başvuru numarası",
        "Bölünmüş başvuru dilekçesi",
        "Yeni istemler",
        "Ücret ödendi (EPATS)",
    ],
    "pct_national_phase": [
        "PCT başvuru numarası",
        "Ulusal faz giriş dilekçesi",
        "Türkçe çeviri",
        "Ücret ödendi (EPATS)",
    ],
}
```

### API endpoints (staff-only)

#### `POST /api/epats-checklists` — create a checklist for a file

```python
class ChecklistCreate(BaseModel):
    file_id: uuid.UUID
    action_type: str  # must be a key in CHECKLIST_TEMPLATES
    title: str
    notes: str | None = None

@router.post("/api/epats-checklists", response_model=ChecklistOut,
             status_code=201)
def create_checklist(body, current_user, db):
    """Creates an epats_checklists row + epats_checklist_items rows from
    the template for the action_type. Records an `epats.checklist.create`
    audit event."""
```

#### `GET /api/epats-checklists?file_id=...` — list checklists for a file

Returns all checklists for the file, with their items.

#### `PATCH /api/epats-checklists/{id}/items/{item_id}` — toggle item

```python
class ChecklistItemToggle(BaseModel):
    is_checked: bool

@router.patch("/api/epats-checklists/{id}/items/{item_id}")
def toggle_item(id, item_id, body, current_user, db):
    """Check/uncheck a checklist item. Sets checked_at when checked."""
```

#### `POST /api/epats-checklists/{id}/file` — record manual filing

```python
class ChecklistFile(BaseModel):
    filed_date: date
    receipt_document_id: uuid.UUID | None = None
    notes: str | None = None

@router.post("/api/epats-checklists/{id}/file", response_model=ChecklistOut)
def record_filing(id, body, current_user, db):
    """Records that the user manually completed the action in EPATS.
    Sets status='filed', filed_date, filed_by, receipt_document_id.
    Records an `epats.checklist.filed` audit event. The UI must show a
    clear disclaimer: 'PatentFlow does not file in EPATS — this
    confirmation records that you completed the action manually.'"""
```

#### `DELETE /api/epats-checklists/{id}` — cancel a checklist

Sets status='cancelled'. Does not delete the row.

### Frontend

- **File detail page**: an "EPATS işlemleri" section showing checklists
  for the file. A "Yeni işlem" button opens a form to select an action
  type and create a checklist. Each checklist shows its items with
  checkboxes, a "Tamamlandı" (filed) button, and a disclaimer.
- **Deadlines page**: checklists with status='preparing' that have a
  related deadline appear as a reminder.

## Acceptance criteria

- [ ] `POST /api/epats-checklists` creates a checklist with template
  items for the given action_type.
- [ ] `GET /api/epats-checklists?file_id=...` returns checklists with
  items, sorted by created_at descending.
- [ ] `PATCH /api/epats-checklists/{id}/items/{item_id}` toggles
  is_checked and sets/clears checked_at.
- [ ] `POST /api/epats-checklists/{id}/file` sets status='filed',
  filed_date, filed_by, and creates an `epats.checklist.filed` audit
  event.
- [ ] `DELETE /api/epats-checklists/{id}` sets status='cancelled'.
- [ ] All endpoints are staff-only (JWT auth, require_staff).
- [ ] Both tables are tenant-scoped and covered by RLS.
- [ ] The file detail page shows an "EPATS işlemleri" section with
  checklists, item checkboxes, and a "Tamamlandı" button with a
  disclaimer that PatentFlow does not file in EPATS.
- [ ] Invalid action_type returns 422.
- [ ] Cross-firm access returns 404 (RLS).

## Test plan

`tests/integration/test_epats_checklists.py`:
- `test_create_checklist_seeds_template_items` — POST with
  action_type='search_request' creates 4 items.
- `test_create_checklist_invalid_action_type_422` — POST with
  action_type='unknown' returns 422.
- `test_list_checklists_by_file` — GET returns checklists for the file.
- `test_toggle_item_sets_checked_at` — PATCH sets is_checked=True and
  checked_at is not null.
- `test_record_filing_sets_status_and_audits` — POST /file sets
  status='filed' and creates an audit event.
- `test_cancel_checklist` — DELETE sets status='cancelled'.
- `test_rls_isolation` — Firm A's checklists are not visible to Firm B.
- `test_non_staff_cannot_access` — client token gets 403.

## New dependencies / infra

None. No new library, service, or infra choice.

## Open questions

- Should checklists auto-create from deadline types? E.g. when a
  "search request" deadline is created, should a checklist auto-create?
  MVP: no — the user creates checklists manually. Auto-creation is a
  follow-up.
- Should the receipt upload be a separate document upload, or a
  dedicated endpoint? MVP: reuse the existing document upload
  (`POST /files/{id}/documents`), then link the document_id in the
  `record_filing` call.
