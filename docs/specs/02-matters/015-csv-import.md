# 015 — CSV import of patent matters

Status: Done

## Problem

A firm coming off Marksoft (or a spreadsheet) has its existing portfolio as a
flat list — potentially hundreds of files. Creating each one through the
"Yeni dosya" form on the dashboard is hours of typing and exactly the kind of
repetitive data entry the product is meant to remove. ADR-0003 decided "CSV
import before direct Marksoft integration"; there is an ADR but no feature
spec, so the import does not exist. This spec is the build contract for it.

## Non-goals

- **No Excel (.xlsx) parsing in this spec.** ADR-0003 says "CSV/Excel," but
  `.xlsx` needs a parsing library (e.g. `openpyxl`), which is a new
  dependency. Per CLAUDE.md a new dependency needs its own ADR before the
  code; ADR-0003 names the strategy, not the library. CSV is parsed with the
  stdlib `csv` module — no new dependency, no new ADR here. Excel support is a
  follow-up spec with its own library ADR. A user with an `.xlsx` export uses
  their spreadsheet app's "Save as CSV" for now.
- **No export.** ADR-0003 mentions import/export; export is a separate spec.
  Import first — the painful direction is getting data *in*.
- **No document or deadline import.** This imports `patent_files` rows only.
  Documents are uploaded per-file (spec 002); deadlines come from extraction
  (spec 004) or manual entry (spec 013). A CSV row has no document blob and
  no deadline semantics.
- **No update/upsert of existing files.** A row whose `application_no` already
  exists in the firm is reported as a duplicate in the preview and **not**
  imported. Upsert ("update the title if the file exists") is a larger spec
  with conflict-resolution questions; the safe MVP behaviour is create-only
  and skip duplicates.
- **No client assignment, no `responsible_user_id`.** The CSV carries no user
  ids (a user id in a spreadsheet is a foot-gun). Imported files get
  `client_user_id = NULL` and `responsible_user_id = NULL`; both are
  assignable later through the existing UI.
- **No async/background processing.** Hundreds of rows parse and insert in
  well under a second; a Procrastinate task here would add complexity for no
  latency win. The whole import is one synchronous request.
- **No partial commit.** The confirm step either creates all valid rows or
  none — a transaction. Half an import that fails on row 47 is worse than a
  clear "fix these 3 rows and retry."

## Interface / contract

### `POST /files/import`  (staff only) -> 200 `ImportPreview`

Accepts `multipart/form-data` with a single `file` field (the CSV). This is
the **dry-run / preview** step — it parses and validates but writes nothing.

```python
class ImportRowResult(BaseModel):
    row_number: int            # 1-based, excluding the header
    application_no: str | None
    title: str | None
    filing_date: date | None
    applicant: str | None
    inventor: str | None
    valid: bool
    errors: list[str]          # empty when valid

class ImportPreview(BaseModel):
    total_rows: int
    valid_rows: int
    invalid_rows: int
    duplicates: int            # valid shape but application_no already exists
    rows: list[ImportRowResult]
    session_token: str         # signed, short-lived; see confirm step
```

- Content-type must be `text/csv` (or `application/vnd.ms-excel`, which
  spreadsheets often stamp on `.csv`). Anything else → 415
  `"Desteklenmeyen dosya türü."`, reusing the existing upload guard's
  message shape.
- Max size: 2 MB (`settings.max_csv_import_bytes`, new setting). Hundreds of
  rows is kilobytes; 2 MB is thousands of rows, well past MVP scale, and
  bounds memory. Over → 413.
- **Required column:** `application_no`. Optional columns: `title`,
  `filing_date` (`YYYY-MM-DD`), `applicant`, `inventor`. The header row is
  matched case-insensitively; unknown columns are ignored (a Marksoft export
  with extra columns imports fine). Missing `application_no` column → the
  whole preview is one error: `total_rows=0`, `rows=[]`, and a top-level
  `error` field is added to `ImportPreview` (see below).
- Per-row validation:
  - `application_no` non-empty (else `"Başvuru no boş."`)
  - `filing_date`, if present, parses as `YYYY-MM-DD` (else `"Tarih formatı
    YYYY-MM-DD olmalı."`)
  - `application_no` uniqueness **within the file** and **against the firm's
    existing files** (else `"Bu başvuru no zaten kayıtlı."` → counted in
    `duplicates`, `valid=False`)
- `session_token` is a signed JWT (reusing `settings.jwt_secret`) carrying
  the SHA-256 of the parsed valid rows' payload and an expiry of 10 minutes.
  The confirm step verifies it, so a confirm cannot insert rows that were not
  previewed (or that were edited after preview). The token carries no PII —
  only a hash and a count.

`ImportPreview` gains an `error: str | None` field (default `None`) for the
"no `application_no` column / empty file" whole-file failures.

### `POST /files/import/confirm`  (staff only) -> 201 `ImportResult`

```python
class ImportResult(BaseModel):
    created: int
    file_ids: list[uuid.UUID]
```

- Accepts `multipart/form-data` with two fields: `file` (the same CSV) and
  `session_token`. The token carries no PII — only a SHA-256 of the parsed
  valid rows' payload and a count — so confirm must re-receive the file to
  have anything to insert. This keeps the feature stateless: no server-side
  preview cache to expire or lose, and the token stays small.
- Verifies the token signature and expiry (401 `"Önizleme süresi doldu.
  Tekrar içe aktarın."` if expired/invalid).
- Re-parses and re-validates the file (same parser/validator as preview) and
  checks that the valid rows' SHA-256 matches the token's hash. A mismatch
  means the file was edited after preview → 409 `"Dosya önizlemeden sonra
  değiştirilmiş."`, nothing inserted.
- Re-checks each `application_no` against the firm's files at confirm time —
  if a file with that number was created between preview and confirm (by
  another tab, another user), that row is skipped and not counted in
  `created`. This is the race the hash cannot catch; the re-check does.
- Inserts all still-valid rows in one transaction. Each inserted file emits a
  `file.create` audit event (spec 014). On success returns the count and ids.

### RLS

No policy change. `patent_files` is already tenant-scoped (ADR-0004) and
client-narrowed (ADR-0007). Both routes are `require_staff`; the INSERTs go
through the RLS-scoped session with `app.firm_id` set, exactly like
`POST /files`.

### Frontend

- Dashboard page (`DashboardPage.tsx`): a new "İçe aktar" card above the
  "Yeni dosya" form (or a tab within it — implementer's choice; a separate
  card is clearer). A file picker (`accept=".csv"`) + "Önizle" button.
- Preview state: a table of the parsed rows, valid rows highlighted, invalid
  rows with their error message inline, duplicates flagged. A summary line
  ("47 satır: 40 geçerli, 5 hatalı, 2 tekrar"). A "İçe aktar (40)" button
  (disabled if `valid_rows == 0`) that calls confirm, and a "İptal" that
  clears the preview.
- On confirm success: a "40 dosya içe aktarıldı." message, the preview
  cleared, and the file list re-fetched (`GET /files`) so the new files
  appear. The session token is held in component state, not localStorage.
- Errors (415/413/whole-file) render as a message above the preview, not a
  table.

## Acceptance criteria

- [ ] A well-formed CSV with N unique `application_no` values (none existing)
      previews `valid_rows=N, invalid_rows=0, duplicates=0`, and confirm
      creates exactly N files, each appearing in `GET /files`
- [ ] A row missing `application_no` is `valid=False` with the right error;
      confirm creates only the valid rows (invalid rows are skipped, not
      blocking)
- [ ] A row whose `application_no` already exists in the firm is flagged as
      a duplicate in the preview and is not created on confirm
- [ ] A duplicate `application_no` *within the CSV itself* is flagged on the
      second occurrence
- [ ] A malformed `filing_date` (e.g. "12/03/2026") is `valid=False` with the
      date-format error
- [ ] An unknown/extra column is ignored; the import succeeds
- [ ] A CSV with no `application_no` column returns a whole-file `error` and
      `valid_rows=0`; confirm is a no-op
- [ ] Confirm without a valid `session_token` (missing, tampered, or expired)
      returns 401 and creates nothing
- [ ] A file created between preview and confirm with a conflicting
      `application_no` is skipped at confirm (re-checked), and `created`
      reflects only the rows actually inserted
- [ ] A client calling either route gets 403 (`require_staff`)
- [ ] A staff user from firm A importing a number that exists in firm B's
      files is **not** flagged as a duplicate (RLS hides firm B) and imports
      successfully — duplicates are firm-scoped
- [ ] Each imported file produces a `file.create` audit event (spec 014)
- [ ] Over-2MB CSV → 413; wrong content-type → 415
- [ ] All 002, 009, 014 acceptance criteria still hold

## Test plan

`tests/integration/test_csv_import.py`, under the existing
`requires_disposable_db` guard:

- happy path: 3-row CSV → preview reports 3 valid, confirm creates 3, each in
  `GET /files`
- duplicate-against-existing: seed a file, import a CSV containing its
  `application_no` → that row is a duplicate in preview, confirm creates the
  others, not it
- duplicate-within-file: two rows same `application_no` → second is flagged
- missing `application_no` column → whole-file error, `valid_rows=0`
- missing `application_no` value on one row → that row invalid, others valid
- bad `filing_date` → that row invalid with date error
- extra column → ignored, import succeeds
- expired/tampered `session_token` on confirm → 401, nothing created
- race: between preview and confirm, create a file with one of the CSV's
  numbers → confirm skips it, `created` is N-1
- cross-firm: firm B has a file with number X; firm A imports X → not a
  duplicate, creates successfully
- client → 403 on both routes
- over-2MB → 413
- each created file has a `file.create` audit event

`tests/unit/test_csv_import.py` — the parser/validator in isolation (no DB):
feed CSV strings, assert the `ImportRowResult` list and the whole-file error.
This is where the column-matching, date-parsing, and within-file duplicate
logic gets pinned; the integration test covers the DB and RLS parts.

## New dependencies / infra

None for CSV (stdlib `csv`). A new `settings.max_csv_import_bytes` setting
(default `2 * 1024 * 1024`). No migration, no ADR — `patent_files` is already
tenant-scoped and RLS-covered. Excel support is a follow-up spec requiring a
library ADR (see non-goals).

## Open questions

1. **Encoding.** Turkish text (`ş`, `ğ`, `ı`) in CSVs from Turkish tools is
   often windows-1254, not UTF-8. Implemented as: try UTF-8, fall back to
   cp1254 on `UnicodeDecodeError`. A BOM (`\ufeff`) at the start of a UTF-8
   file is stripped. If both fail, the whole-file `error` names encoding.
2. **Header detection.** What if the CSV has no header row? Out of scope —
   the contract is "row 1 is the header." A headerless file mis-parses and
   the user sees it in the preview (row 1's values treated as a header). A
   "no header" mode is a follow-up if real exports need it.
3. **Delimiters.** Semicolon is common in Turkish-locale Excel CSV exports.
   Implemented as `csv.Sniffer` to detect `,` vs `;`; falls back to `,` if the
   sniffer is unsure. Sniffing only the first 2 KB to bound the cost.
