# 0012 — ETEBS one-download safety: persist-raw-then-parse

Status: Proposed

## Context

The TÜRKPATENT ETEBS Web Servis Teknik Dokümanı states that a
`DOWNLOAD_DOCUMENT` request can be made **only once** per evrak, and
defines error code `005` as `Daha Önce İndirilmiş Evrak` (previously
downloaded document). Once TÜRKPATENT has returned a document for an
`EVRAK_NO`, a second call for the same evrak fails with `005`.

Spec 019 (Status: Done) implemented the ETEBS ingest pipeline as a single
Procrastinate task `pull_etebs_notifications` with `retry=2`. The task, per
evrak: duplicate-check (committed rows only) → `download_document` →
base64-decode → save to storage → `db.add(Document)` → `db.flush` → … → a
single `db.commit()` at the very end. There is no raw-response persistence,
no checksum, and no per-evrak download ledger.

This creates a data-loss window. If the task fails *after* TÜRKPATENT
returns a document (which marks it downloaded) but *before* the final
`commit()`, the DB has no row for that `evrak_no`. Procrastinate retries the
whole task → the duplicate check sees nothing → calls `DOWNLOAD_DOCUMENT`
again → `005` → `ETEBSError` → retries exhausted → **the document is lost
to PatentFlow**. Existing tests (`test_etebs_task.py`) do not cover this
path.

A legally important mitigating fact: the human has already logged into
ETEBS and legally received the tebliğ before generating the token. So a
document "lost to PatentFlow" is **not legally lost** — it remains in the
firm's ETEBS mailbox and can be retrieved manually from the ETEBS UI. The
ADR's goal is to make losing it to PatentFlow vanishingly rare, not to
handle a legal-loss scenario (which cannot occur by design — see spec 019
non-goal: no e-signature automation).

## Decision

**Split ingestion into two phases. The download phase is at-most-once per
evrak and persists the raw payload durably before any parsing. The
processing phase is freely retryable and never calls `DOWNLOAD_DOCUMENT`.**

```
Phase 1 — fetch + persist (at-most-once per evrak, retry=0)
  for each notification:
    if ledger row exists for evrak_no with status >= downloaded: skip
    if raw blob exists in storage for evrak_no: skip download, reuse
    call DOWNLOAD_DOCUMENT once
    decode base64 → write raw PDF bytes to storage (deterministic key)
    write etebs_downloads ledger row (evrak_no, raw_hash, downloaded_at,
                                      status="downloaded")
    commit immediately (per evrak)

Phase 2 — process (retryable, reads from storage, never re-downloads)
  for each ledger row with status="downloaded":
    read raw bytes from storage
    match dosya_no → matter (ADR-0010 cache, else create stub)
    create Document rows, enqueue OCR, record audit
    ledger status → "processed"
    commit
```

Concretely:

1. **New `etebs_downloads` ledger table** (tenant-scoped, RLS per
   ADR-0004). This **supersedes spec 019's non-goal** "no new tenant-scoped
   tables." The one-download constraint makes a durable per-evrak download
   record a requirement, not an optimization. Columns: `firm_id`,
   `evrak_no` (unique per firm), `dosya_no`, `raw_storage_key`,
   `raw_response_hash`, `downloaded_at`, `status` (`downloaded` |
   `processed` | `failed`), `source_metadata` (JSONB — the full
   `ETEBSNotification` fields). Raw PDF bytes live in object storage, not
   the DB.

2. **Storage check before download.** Before calling `DOWNLOAD_DOCUMENT`,
   the task checks for an existing raw blob at the deterministic storage
   key `etebs/{firm_id}/{evrak_no}.pdf`. If present, the download is
   skipped and Phase 2 reads from it. This closes the window between
   "TÜRKPATENT returned the doc" and "ledger row committed": even if the
   ledger commit fails, the bytes are already durably stored, and a retry
   reuses them instead of re-calling the API.

3. **Download phase is non-retryable.** The fetch+persist sub-task uses
   `retry=0`. A network failure *before* TÜRKPATENT returns is safe to
   retry (the evrak was never marked downloaded), so the storage-check
   guard makes a guarded retry acceptable — but the default is no
   automatic retry on the download call itself; the operator re-triggers
   the pull. The processing phase keeps `retry=2` because it only reads
   local storage + DB.

4. **Per-evrak commit in Phase 1.** Each evrak's ledger row is committed
   independently, not in one giant end-of-task commit. A crash mid-batch
   loses no already-downloaded evrak.

5. **`005` is treated as "already have it", not an error, when a raw blob
   or ledger row exists.** If `DOWNLOAD_DOCUMENT` returns `005` and we
   have no local copy, that is a true loss event: log it loudly, mark the
   ledger `failed`, and surface it for manual recovery (the operator
   downloads from the ETEBS UI and uploads the PDF — the legal copy is
   safe).

## Alternatives considered

- **Keep the single-task design, just remove `retry`.** Rejected: removing
  retry reduces the loss window but does not eliminate it, and a transient
  DB/network failure after a successful download still loses the document
  with no recovery path inside PatentFlow. The two-phase split makes
  recovery structural, not luck-based.

- **Store the raw base64 response in the DB ledger row.** Rejected: base64
  PDF payloads are large and would bloat Postgres. Raw bytes belong in
  object storage (same as manual uploads); the DB holds only the hash and
  storage key.

- **Retry `DOWNLOAD_DOCUMENT` on `005` by reusing a cached response.**
  Rejected as the primary design: there is no cached response to reuse
  without the persist-first pattern this ADR adopts. Once the persist-first
  pattern is in place, `005`-with-local-copy is already handled by rule 5
  above without a "retry."

- **Ask TÜRKPATENT to relax the one-download restriction.** Out of scope:
  we do not control TÜRKPATENT's API. The ADR assumes the restriction is
  enforced as documented. (See open question in spec 019: the exact
  semantics must be confirmed against a live system before production.)

## Consequences

**Easier:**
- The processing phase (parse, match, OCR enqueue, audit) can be retried
  freely without any risk of hitting `005`. It never calls the download
  endpoint.
- Crash recovery is deterministic: a re-run of the pull resumes from the
  ledger — already-downloaded evrak are reused from storage, not
  re-fetched.
- The ledger gives observability: per-evrak download status, hash for
  integrity, and a clear `failed` state for manual recovery.

**Harder:**
- One new tenant-scoped table (`etebs_downloads`) with its own RLS policy
  (ADR-0004). This reverses a spec 019 non-goal — justified by the
  one-download constraint, not by general preference.
- Two Procrastinate tasks (or two phases) instead of one. Slightly more
  moving parts, but each is simpler and has a clearer retry contract.
- Per-evrak commits in Phase 1 are more DB round-trips than one end-of-task
  commit. At MVP volume (20–25 tebliğ/day) this is negligible.

**Locked in:**
- The persist-raw-before-parse ordering. Any future change to the ingest
  pipeline must preserve "durable copy of the downloaded bytes exists
  before any processing depends on it."

## Revisit trigger

- TÜRKPATENT confirms (via a live production test) that `005` is *not*
  actually enforced, or that a document can be re-downloaded within the
  24h token window → the storage-check guard can be dropped and the
  pipeline simplified back toward a single task.
- ETEBS volume exceeds ~500 tebliğ/day per firm → per-evrak commit cost
  may warrant batching in Phase 1.
- TÜRKPATENT adds a bulk-download or re-download endpoint → the at-most-once
  assumption changes and this ADR should be reconsidered.
