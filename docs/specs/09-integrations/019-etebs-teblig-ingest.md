# 019 — ETEBS tebliğ auto-ingest

Status: Done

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

### Procrastinate task (`app/tasks.py`)

```python
@procrastinate_app.task(queue="ocr_high", retry=2)
def pull_etebs_notifications(firm_id: str) -> None:
    """Pull daily tebliğ from ETEBS → download each document →
    store as Document rows → enqueue OCR for each."""
```

The task is **firm-scoped**: it takes `firm_id` and sets `app.firm_id`
for RLS (same pattern as `process_document_ocr`). The ETEBS token is
firm-specific (each firm has its own ETEBS account).

### API endpoint (`app/routers/etebs.py`)

```
POST /etebs/pull   (staff only)  -> 202 Accepted
    Triggers pull_etebs_notifications task for the caller's firm.
    Returns job info.

GET  /etebs/status (staff only)  -> 200
    Returns token status (set/expired), last pull time, last pull count.
```

### Document storage

Each tebliğ PDF is stored as a `Document` row:

- `document_type = "tebligat"` (new type value, no schema change needed —
  it's a string column)
- `original_filename = f"{evrak_no}.pdf"`
- `storage_key` = generated UUID-based key (same as manual upload)
- `processed_status = "pending"` → OCR pipeline picks it up
- `extracted_data` = the full ETEBS notification metadata (evrak_no,
  dosya_no, dosya_turu, teblig_tarihi, etc.) — stored at ingestion time,
  before OCR runs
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
- [ ] `POST /etebs/pull` enqueues the `pull_etebs_notifications` task
      and returns 202.
- [ ] The task downloads each tebliğ PDF, stores it as a `Document` with
      `document_type = "tebligat"`, and enqueues OCR for each.
- [ ] ETEBS notification metadata is stored in `documents.extracted_data`
      at ingestion time.
- [ ] Tebliğ with a matching `dosya_no` → `application_no` is attached
      to the existing matter; unmatched creates a new matter.
- [ ] Duplicate tebliğ (same `evrak_no` already ingested) is skipped, not
      re-downloaded.
- [ ] All DB writes are firm-scoped via `app.firm_id` (ADR-0004).
- [ ] An audit event is recorded for each ingested tebliğ
      (`action = "etebs.ingest"`, `target_type = "document"`).

## Test plan

- `tests/unit/test_etebs_client.py` — mock httpx responses for both
  endpoints, verify parsing, verify error-code-to-exception mapping.
- `tests/unit/test_etebs_task.py` — mock the ETEBS client, verify the
  task stores documents, matches matters, enqueues OCR, records audit
  events, and skips duplicates.

## New dependencies / infra

None. Uses `httpx` (already a dependency for OpenRouter) and the
existing Procrastinate + storage + OCR pipeline.

## Open questions

- **Token management:** the token is valid 24h and obtained manually from
  the ETEBS UI. How does the admin enter it? A settings endpoint or a
  per-firm config field? For MVP: env var `ETEBS_TOKEN` (one firm). Per-
  firm token storage is a later concern.
- **Scheduling:** should the pull run automatically on a cron, or only
  on manual trigger via `POST /etebs/pull`? MVP: manual trigger only;
  cron scheduling is a separate spec.
- **Dosya_turu mapping:** ETEBS returns "MARKA", "TASARIM", "PATENT" etc.
  Should this map to a `patent_files` field? Currently `patent_files` has
  no `type` column. For MVP: store in `extracted_data` only; the
  patent-vs-trademark-vs-design scope decision (ADR-0008) is separate.
