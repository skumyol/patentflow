# 024 — IP type field on matters

Status: Draft

## Problem

ADR-0008 decided the product supports all TÜRKPATENT IP types (patent,
trademark, design, utility model), not just patents. But `patent_files`
has no `ip_type` column — the ETEBS ingestion stores `dosya_turu` in
document metadata only, the CSV import has no type column, and the UI
can't distinguish a trademark from a patent. This spec adds the column
and wires it through the stack.

## Non-goals

- **No table rename.** ADR-0008 explicitly keeps `patent_files` as the
  table name. Renaming is ~50 files of churn for zero user benefit.
- **No CHECK constraint on `ip_type`.** The IP type set is open
  (TÜRKPATENT may add new categories). A free-string column with
  app-level mapping is more resilient than a DB enum.
- **No type-specific deadline rules.** That's spec 023's concern. This
  spec just adds the field; spec 023's rule library can use it later.
- **No per-firm "enabled IP types" setting.** All firms see all types.
  A per-firm setting is a V2 concern if a patent-only firm finds the
  trademark/design options confusing.

## Interface / contract

### DB migration

Add nullable column `ip_type VARCHAR(20)` to `patent_files`. No default,
no CHECK constraint. Existing rows get `NULL` (= unspecified).

```sql
ALTER TABLE patent_files ADD COLUMN ip_type VARCHAR(20);
```

No RLS policy change — `ip_type` is on an existing tenant-scoped table
already covered by the `patent_files` RLS policy (ADR-0004).

### Model (`app/models.py`)

```python
class PatentFile(Base):
    ...
    ip_type: Mapped[str | None] = mapped_column(String(20), nullable=True)
```

### Schemas (`app/schemas.py`)

```python
class PatentFileCreate(BaseModel):
    ...
    ip_type: str | None = None

class PatentFileUpdate(BaseModel):
    ...
    ip_type: str | None = None

class PatentFileOut(BaseModel):
    ...
    ip_type: str | None
```

`PatentFileDetailOut` inherits from `PatentFileOut` and gains `ip_type`
automatically.

### ETEBS ingestion (`app/tasks.py`)

`_find_or_create_file` gains an `ip_type` parameter. When creating a new
matter, it sets `ip_type` from the ETEBS `DOSYA_TURU` field. The mapping
lives in a new helper in `app/etebs.py`:

```python
DOSYA_TURU_MAP: dict[str, str] = {
    "PATENT": "patent",
    "MARKA": "trademark",
    "TASARIM": "design",
    "FAYDALI MODEL": "utility_model",
}

def map_dosya_turu(dosya_turu: str) -> str:
    """Map ETEBS DOSYA_TURU to ip_type. Unknown values are lowercased
    and returned as-is — the column is a free string."""
    return DOSYA_TURU_MAP.get(dosya_turu.upper(), dosya_turu.lower())
```

The task call site changes from:
`_find_or_create_file(db, firm_id, notif.dosya_no)`
to:
`_find_or_create_file(db, firm_id, notif.dosya_no, map_dosya_turu(notif.dosya_turu))`

Existing matched matters are **not** updated — if a matter already exists
with `ip_type=NULL`, the ETEBS pull doesn't retroactively set it. The
user can edit it manually. (Rationale: the tebliğ might be for a
different IP type than the matter was originally created as — unlikely
but possible, and overwriting silently is worse than leaving it empty.)

### CSV import (`app/csv_import.py`)

`OPTIONAL_COLUMNS` gains `"ip_type"`. `ParsedRow` gains `ip_type: str |
None`. Header matching accepts `ip_type`, `ip türü`, `tür` as synonyms
(case-insensitive, same as existing headers). The import route passes
`ip_type` to the `PatentFileCreate` constructor.

### File list filter (`app/routers/files.py`)

`GET /files` gains an optional `ip_type` query parameter, same pattern
as the existing `status` filter — exact match, no firm_id filter (RLS
supplies it).

### Frontend

- **Dashboard file list:** each file row shows an IP type badge next to
  the application number. A new filter dropdown ("Tüm türler" /
  "Patent" / "Marka" / "Tasarım" / "Faydalı model") filters by
  `ip_type`. The filter sends `?ip_type=trademark` to `GET /files`.
- **File detail page:** the header shows the IP type badge.
- **New file form:** gains an optional "IP türü" select dropdown.
- **`ipTypeLabel` helper in `lib/status.ts`:** maps `ip_type` values to
  Turkish labels: patent→"Patent", trademark→"Marka", design→"Tasarım",
  utility_model→"Faydalı model". Unknown values are capitalized and
  shown as-is. `NULL` → no badge (not "Bilinmiyor").

## Acceptance criteria

- [ ] `patent_files.ip_type` column exists, nullable, no CHECK constraint.
- [ ] `GET /files?ip_type=trademark` returns only trademark matters.
- [ ] Creating a file with `ip_type="trademark"` stores and returns it.
- [ ] Updating a file's `ip_type` via `PATCH /files/{id}` works.
- [ ] ETEBS ingestion sets `ip_type` on newly created matters from
      `DOSYA_TURU` (MARKA→trademark, TASARIM→design, etc.).
- [ ] ETEBS ingestion does **not** overwrite `ip_type` on existing
      matched matters.
- [ ] CSV import with an `ip_type` column populates the field.
- [ ] CSV import without an `ip_type` column imports fine (field stays
      NULL).
- [ ] The dashboard shows an IP type badge per file and a filter
      dropdown.
- [ ] The file detail page shows the IP type badge.
- [ ] The new-file form has an optional IP type dropdown.
- [ ] Matters with `ip_type=NULL` show no badge (not "Bilinmiyor").

## Test plan

`tests/integration/test_ip_type.py`:
- Create file with ip_type → stored and returned.
- Filter `GET /files?ip_type=trademark` → only trademarks.
- Update ip_type via PATCH → changed.
- ETEBS `_find_or_create_file` with ip_type → new matter has it set.
- ETEBS `_find_or_create_file` on existing matter → ip_type not
  overwritten.
- CSV import with ip_type column → field populated.
- CSV import without ip_type column → field NULL, import succeeds.

`tests/unit/test_csv_import.py`:
- `parse_csv` with an `ip_type` column → `ParsedRow.ip_type` populated.
- `parse_csv` with `IP türü` header → recognized as `ip_type`.
- `parse_csv` without ip_type column → `ParsedRow.ip_type` is None.

`tests/unit/test_etebs_client.py`:
- `map_dosya_turu("MARKA")` → `"trademark"`.
- `map_dosya_turu("TASARIM")` → `"design"`.
- `map_dosya_turu("UNKNOWN")` → `"unknown"` (lowercased, not dropped).

## New dependencies / infra

None. One Alembic migration (add nullable column). No new tables, no
new RLS policies, no new libraries.

## Open questions

None currently. ADR-0008 resolved the scope question; this spec is the
implementation.
