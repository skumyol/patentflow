# 019 — ETEBS tebliğ auto-ingest

Status: Done (ADR-0012 two-phase revision implemented: etebs_downloads
ledger, fetch_and_persist_etebs + process_etebs_downloads)

> **Revision note (ADR-0012):** the original single-task design has a
> data-loss window on retry (download succeeds → commit fails → retry hits
> error `005` → document lost). The interface below is updated to the
> two-phase persist-raw-then-parse pattern. The "no new tenant-scoped
> tables" non-goal is **superseded** by ADR-0012, which justifies a new
> `etebs_downloads` ledger table. Sections marked **[ADR-0012]** below
> reflect the revision.

## Problem

Mert (Yedi Kıta Patent) spends 3–4 hours/day downloading tebliğ from
TÜRKPATENT via e-imza, uploading each to Marksoft, and emailing clients.
For 20–25 tebliğ in a day this is the single biggest operational pain
point the product can eliminate. The ETEBS Web Service (technical
document received 2026-08-07) provides a REST API for pulling daily
notifications and downloading their PDFs — this spec covers the
PatentFlow side: pull, store, OCR, extract. Marksoft write-back and
client email are out of scope (blocked on no public Marksoft write API
and no mail infrastructure, respectively).

## Non-goals

- **No Marksoft upload.** No public API for writing to Marksoft (research
  §4.3). Mert can still upload manually from PatentFlow's organized view.
- **No client email.** No mail infrastructure exists (spec 010 non-goal).
  A separate email spec is needed.
- **No automatic EPATS filing.** No public filing API (research §3.2).
- **No token automation.** The ETEBS token is obtained manually from the
  ETEBS UI and is valid 24 hours. This spec does not automate e-Devlet
  login. The admin enters the token into PatentFlow; the system uses it
  until it expires, then alerts.
- **No deadline rule engine.** Extracted deadlines are candidates, same
  as the existing OCR pipeline (spec 004). Phase 3 is separate.
- **No new tenant-scoped tables.** Tebliğ documents are stored as
  `documents` rows (same as manual upload). ETEBS notification metadata
  is stored in `documents.extracted_data` JSONB. No new tables, no new
  RLS policies.
  **[ADR-0012] Superseded:** a new `etebs_downloads` ledger table is
  required for one-download safety. See ADR-0012 and the interface below.

## Interface / contract

### ETEBS client (`app/etebs.py`)

Two methods matching the technical document:

```python
class ETEBSClient:
    def __init__(self, token: str, *, base_url: str, timeout: float = 30.0): ...

    async def get_daily_notifications(self) -> list[ETEBSNotification]: ...
    async def download_document(self, evrak_no: str) -> list[ETEBSDocumentPart]: ...
    async def close(self) -> None: ...
```

```python
@dataclass(frozen=True)
class ETEBSNotification:
    evrak_no: str           # "2020-OE-XXXXXX"
    dosya_no: str           # "2020/XXXX"
    dosya_turu: str         # "MARKA" | "TASARIM" | "PATENT" | ...
    uygulama_konma_tarihi: datetime  # mailbox deposit time
    belge_tarihi: datetime           # document creation time
    belge_aciklamasi: str            # description
    ilgili_vekil: str                # related representative
    teblig_tarihi: datetime          # service date
    tebellugeden: str                # recipient

@dataclass(frozen=True)
class ETEBSDocumentPart:
    evrak_no: str
    belge_aciklamasi: str
    base64_content: str      # base64-encoded PDF
```

Error handling: the API returns `IslemSonucKod` + `IslemSonucAck` on
error. The client raises `ETEBSError` with the code and message.

| Code | Meaning |
|---|---|
| 001 | Eksik Parametre (missing parameter) |
| 002 | Hatalı Token (invalid/expired token) |
| 003 | Sistem Hatası (system error) |
| 004 | Hatalı Evrak Numarası (invalid document number) |
| 005 | Daha Önce İndirilmiş Evrak (already downloaded) |
| 006 | Evraka Ait Ek Bulunamadı (no attachment found) |

### Settings additions (`app/core/settings.py`)

```python
etebs_base_url: str = "https://epats.turkpatent.gov.tr/service/TP"
etebs_token: str | None = None  # set per-firm via admin, 24h validity
```

No production-check needed for `etebs_token` — it's optional (the feature
is disabled when unset).

### Procrastinate tasks (`app/tasks.py`) — **[ADR-0012] two-phase**

The original single task is split into a non-retryable fetch+persist
phase and a retryable processing phase. The download endpoint is called
only in Phase 1, at most once per evrak.

```python
@procrastinate_app.task(queue="ocr_high", retry=0)   # at-most-once
def fetch_and_persist_etebs(firm_id: str) -> None:
    """Phase 1: for each notification, if no ledger row and no raw blob
    in storage, call DOWNLOAD_DOCUMENT once, decode, write raw PDF bytes
    to storage at etebs/{firm_id}/{evrak_no}.pdf, write an
    etebs_downloads ledger row (status='downloaded'), commit per evrak.
    Then defer process_etebs_downloads for the firm."""

@procrastinate_app.task(queue="ocr_high", retry=2)   # freely retryable
def process_etebs_downloads(firm_id: str) -> None:
    """Phase 2: for each ledger row with status='downloaded', read raw
    bytes from storage (never call DOWNLOAD_DOCUMENT), match dosya_no →
    matter, create Document rows, enqueue OCR, record audit, set
    status='processed'. Never calls the ETEBS download endpoint."""
```

Both tasks are **firm-scoped**: they take `firm_id` and set `app.firm_id`
for RLS (same pattern as `process_document_ocr`). The ETEBS token is
firm-specific. `POST /etebs/pull` now defers `fetch_and_persist_etebs`,
which in turn defers `process_etebs_downloads`.

### `etebs_downloads` ledger table — **[ADR-0012]**

Tenant-scoped, covered by the RLS policy (ADR-0004). One row per
`evrak_no` per firm.

| Column | Type | Notes |
|---|---|---|
| `id` | uuid | PK |
| `firm_id` | uuid | FK → firms, RLS-scoped |
| `evrak_no` | text | unique per firm |
| `dosya_no` | text | from notification |
| `raw_storage_key` | text | `etebs/{firm_id}/{evrak_no}.pdf` |
| `raw_response_hash` | text | sha256 of raw decoded bytes |
| `downloaded_at` | timestamptz | when DOWNLOAD_DOCUMENT succeeded |
| `status` | text | `downloaded` \| `processed` \| `failed` |
| `source_metadata` | jsonb | full ETEBSNotification fields |

Raw PDF bytes live in object storage (same store as manual uploads), not
in the DB. The duplicate check in Phase 1 reads this table (and the
storage key) instead of `documents.extracted_data`.

### API endpoint (`app/routers/etebs.py`)

```
POST /etebs/pull   (staff only)  -> 202 Accepted
    [ADR-0012] Defers fetch_and_persist_etebs for the caller's firm
    (which in turn defers process_etebs_downloads). Returns job info.

GET  /etebs/status (staff only)  -> 200
    Returns token status (set/expired), last pull time, last pull count.
```

### Document storage — **[ADR-0012]**

Each tebliğ PDF is stored as a `Document` row, created in Phase 2 from
the raw bytes already persisted in Phase 1:

- `document_type = "tebligat"` (new type value, no schema change needed —
  it's a string column)
- `original_filename = f"{evrak_no}.pdf"`
- `storage_key` = the same `etebs/{firm_id}/{evrak_no}.pdf` key written
  in Phase 1 (no copy; the raw blob becomes the document's storage key)
- `processed_status = "pending"` → OCR pipeline picks it up
- `extracted_data` = the ETEBS notification metadata, copied from the
  ledger row's `source_metadata` (evrak_no, dosya_no, dosya_turu,
  teblig_tarihi, etc.)
- `uploaded_by = None` (system-ingested, not a user upload)

### Matter matching

The tebliğ `dosya_no` (e.g. "2026/030966") is matched against
`patent_files.application_no`. If a match is found, the document is
attached to that matter. If no match is found, a new `patent_files` row
is created with `application_no = dosya_no` and `status = "active"` —
the user reviews and fills in details later.

## Acceptance criteria

- [ ] `ETEBSClient.get_daily_notifications()` returns parsed
      `ETEBSNotification` objects from the API response.
- [ ] `ETEBSClient.download_document(evrak_no)` returns
      `ETEBSDocumentPart` objects with base64 content.
- [ ] Invalid/expired token (code 002) raises `ETEBSError` with a clear
      message, not a generic HTTP error.
- [ ] `POST /etebs/pull` enqueues `fetch_and_persist_etebs` and returns
      202. **[ADR-0012]**
- [ ] **[ADR-0012]** Phase 1 (`fetch_and_persist_etebs`) calls
      `DOWNLOAD_DOCUMENT` at most once per evrak: if a ledger row or a
      raw blob at `etebs/{firm_id}/{evrak_no}.pdf` already exists, the
      download is skipped.
- [ ] **[ADR-0012]** Phase 1 writes the raw PDF bytes to storage and
      commits the `etebs_downloads` ledger row (status=`downloaded`)
      **before** any parsing/matter-matching, per evrak.
- [ ] **[ADR-0012]** Phase 2 (`process_etebs_downloads`) never calls
      `DOWNLOAD_DOCUMENT`; it reads raw bytes from storage and creates
      `Document` rows with `document_type = "tebligat"`, then enqueues
      OCR.
- [ ] ETEBS notification metadata is stored in the ledger's
      `source_metadata` (Phase 1) and copied to `documents.extracted_data`
      (Phase 2).
- [ ] Tebliğ with a matching `dosya_no` → `application_no` is attached
      to the existing matter; unmatched creates a new matter.
- [ ] Duplicate tebliğ (same `evrak_no` already in the ledger) is
      skipped, not re-downloaded.
- [ ] **[ADR-0012]** If `DOWNLOAD_DOCUMENT` returns `005` and a local
      raw blob exists, Phase 1 reuses the blob (not an error). If `005`
      is returned with no local blob, the ledger row is marked `failed`
      and the event is logged for manual recovery.
- [ ] All DB writes are firm-scoped via `app.firm_id` (ADR-0004),
      including the new `etebs_downloads` table.
- [ ] An audit event is recorded for each ingested tebliğ
      (`action = "etebs.ingest"`, `target_type = "document"`).

## Test plan

- `tests/unit/test_etebs_client.py` — mock httpx responses for both
  endpoints, verify parsing, verify error-code-to-exception mapping.
- `tests/unit/test_etebs_task.py` — mock the ETEBS client and storage:
  - Phase 1 stores raw bytes + ledger row, skips when ledger/blob
    exists, commits per evrak.
  - Phase 2 reads from storage, creates Documents, matches matters,
    enqueues OCR, records audit, skips processed ledger rows.
  - **[ADR-0012]** The loss-window test: simulate a crash after
    `DOWNLOAD_DOCUMENT` succeeds but before the Phase 2 Document commit;
    re-run the pull and assert `DOWNLOAD_DOCUMENT` is **not** called
    again (the raw blob / ledger row is reused) and the Document is
    created from storage.
  - **[ADR-0012]** `005`-with-local-blob reuses the blob; `005`-with-no-
    blob marks the ledger `failed`.

## New dependencies / infra

None new. Uses `httpx` (already a dependency for OpenRouter) and the
existing Procrastinate + storage + OCR pipeline. **[ADR-0012]** adds one
new tenant-scoped table (`etebs_downloads`) with an RLS policy —
justified by ADR-0012, not a new external dependency.

## Open questions

- **Token management:** the token is valid 24h and obtained manually from
  the ETEBS UI. How does the admin enter it? A settings endpoint or a
  per-firm config field? For MVP: env var `ETEBS_TOKEN` (one firm). Per-
  firm token storage is a later concern. (Addressed by the UX spec for
  the token-paste dashboard — see separate spec.)
- **Scheduling:** should the pull run automatically on a cron, or only
  on manual trigger via `POST /etebs/pull`? MVP: manual trigger only;
  cron scheduling is a separate spec.
- **Dosya_turu mapping:** ETEBS returns "MARKA", "TASARIM", "PATENT" etc.
  Should this map to a `patent_files` field? Currently `patent_files` has
  no `type` column. For MVP: store in `extracted_data` only; the
  patent-vs-trademark-vs-design scope decision (ADR-0008) is separate.
- **[ADR-0012] Live one-download semantics:** the technical document says
  `DOWNLOAD_DOCUMENT` can be called only once and defines error `005`.
  Before production, confirm against a live ETEBS account whether `005`
  is enforced strictly (truly one call ever) or whether re-download is
  possible within the 24h token window. If re-download is allowed, the
  storage-check guard can be simplified. This requires the customer to
  screen-share ETEBS (also needed for the token-UX question above).
