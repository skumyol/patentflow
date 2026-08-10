"""Procrastinate task definitions for OCR processing, AI draft generation,
ETEBS tebliğ ingestion (ADR-0012 two-phase), and outbound email/SMS.

Per ADR-0002: Postgres LISTEN/NOTIFY-backed queue, no Redis.
Per ADR-0004: every task touching a tenant-scoped table must take
firm_id explicitly and SET LOCAL app.firm_id itself — the worker
has no HTTP request/JWT to derive it from.
"""

import asyncio
import base64
import hashlib
import logging
import uuid
from dataclasses import asdict
from datetime import UTC, datetime

from procrastinate import App as ProcrastinateApp
from procrastinate import PsycopgConnector
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.ai_draft import UnknownTemplateError, build_prompt, generate
from app.audit import record_audit
from app.core.database import engine
from app.core.settings import settings
from app.email import _record_email_audit, _smtp_send
from app.etebs import ETEBSClient, ETEBSError, ETEBSTokenExpiredError, map_dosya_turu
from app.extraction import create_deadline_from_extraction, extract
from app.models import (
    AIDraft,
    ClaimComparison,
    ClaimComparisonElement,
    ClassificationSuggestion,
    Document,
    Email,
    EtebsDownload,
    Firm,
    MarksoftMatter,
    PatentCorpus,
    PatentFile,
    PriorArtResult,
    PriorArtSearch,
    SmsMessage,
)
from app.sms import _iletimerkezi_send, _record_sms_audit, _resolve_sms_credentials
from app.storage import LocalDiskStorage
from app.vision import Qwen35Encoder
from app.websocket import notify_document_processed, notify_draft_ready

logger = logging.getLogger(__name__)

procrastinate_app = ProcrastinateApp(
    connector=PsycopgConnector(
        conninfo=settings.procrastinate_database_url,
    ),
    worker_defaults={"queues": ["ocr_high", "ai_draft", "email"]},
)

_encoder = Qwen35Encoder()
_storage = LocalDiskStorage(settings.storage_root)


_SET_FIRM_ID = text("SELECT set_config('app.firm_id', :fid, true)")


def _get_worker_session(firm_id: uuid.UUID) -> Session:
    """Create a session for a background task and set app.firm_id
    for RLS before any query runs (ADR-0004). Reuses the app's shared
    engine/pool -- creating a fresh engine per task call (as this used to)
    leaks a connection pool every single invocation."""
    session = Session(engine)
    session.execute(_SET_FIRM_ID, {"fid": str(firm_id)})
    return session


@procrastinate_app.task(queue="ocr_high", retry=3)
def process_document_ocr(document_id: str, firm_id: str) -> None:
    """OCR pipeline: load document bytes → encode via Qwen3.5-9B →
    store OCR text → run extraction → create deadline if applicable.
    On any exception: mark as failed with error message, re-raise
    so Procrastinate's retry policy applies."""
    db = _get_worker_session(uuid.UUID(firm_id))
    try:
        doc = db.get_one(Document, uuid.UUID(document_id))
        file = db.get_one(PatentFile, doc.file_id)

        image_bytes = _storage.get(doc.storage_key)
        result = _encoder.encode_sync(image_bytes)  # see note below

        doc.ocr_text = result["text"]
        doc.processed_status = "processed"
        doc.processing_error = None

        parsed = extract(result["text"])
        doc.extracted_data = asdict(parsed)
        doc.extracted_data_version = 1

        deadline = create_deadline_from_extraction(
            file.id, parsed, file, db=db, firm_id=uuid.UUID(firm_id)
        )
        if deadline:
            db.add(deadline)
            db.flush()  # populate deadline.id before recording the audit row
            record_audit(
                db,
                firm_id=uuid.UUID(firm_id),
                actor=None,
                action="deadline.create",
                target_type="deadline",
                target_id=deadline.id,
                metadata={
                    "source": "extraction",
                    "document_id": str(document_id),
                    "file_id": str(file.id),
                    "deadline_type": deadline.deadline_type,
                },
            )

        db.commit()
        notify_document_processed(str(firm_id), str(document_id), "processed")
    except Exception as exc:
        db.rollback()
        db.execute(_SET_FIRM_ID, {"fid": str(firm_id)})
        doc = db.get_one(Document, document_id)
        doc.processed_status = "failed"
        doc.processing_error = str(exc)
        db.commit()
        notify_document_processed(str(firm_id), str(document_id), "failed")
        raise
    finally:
        db.close()


@procrastinate_app.task(queue="ai_draft", retry=2)
def generate_ai_draft(
    draft_id: str,
    file_id: str,
    firm_id: str,
    template_name: str,
    params: dict,
) -> None:
    """AI draft generation: build prompt from template + file context →
    call OpenRouter text model → persist output. On failure: mark
    draft as failed, re-raise for retry."""
    import asyncio

    db = _get_worker_session(uuid.UUID(firm_id))
    try:
        draft = db.get_one(AIDraft, uuid.UUID(draft_id))
        file = db.get_one(PatentFile, uuid.UUID(file_id))

        prompt = build_prompt(template_name, file, params)
        output_text, token_usage = asyncio.run(generate(prompt))

        draft.output_text = output_text
        draft.token_usage = token_usage
        draft.model_used = settings.openrouter_text_model
        draft.status = "ready"
        db.commit()

        notify_draft_ready(str(firm_id), str(draft_id), str(file_id))
    except UnknownTemplateError as exc:
        db.rollback()
        db.execute(_SET_FIRM_ID, {"fid": str(firm_id)})
        draft = db.get_one(AIDraft, draft_id)
        draft.status = "failed"
        draft.output_text = str(exc)
        db.commit()
        notify_draft_ready(str(firm_id), str(draft_id), str(file_id), "failed")
        raise
    except Exception:
        db.rollback()
        db.execute(_SET_FIRM_ID, {"fid": str(firm_id)})
        draft = db.get_one(AIDraft, draft_id)
        draft.status = "failed"
        db.commit()
        notify_draft_ready(str(firm_id), str(draft_id), str(file_id), "failed")
        raise
    finally:
        db.close()


# --- ETEBS tebliğ ingestion (spec 019 / ADR-0012 two-phase) ---
#
# TÜRKPATENT's DOWNLOAD_DOCUMENT endpoint can be called only once per evrak
# (error 005 on re-download). To make a crash between "TÜRKPATENT returned
# the document" and "Document row committed" non-fatal, ingestion is split:
#
#   Phase 1 (fetch_and_persist_etebs, retry=0): download each new evrak at
#   most once, write the raw PDF bytes to storage at a deterministic key,
#   write an etebs_downloads ledger row, commit per evrak. Then defer
#   Phase 2.
#
#   Phase 2 (process_etebs_downloads, retry=2): read raw bytes from
#   storage (NEVER calls DOWNLOAD_DOCUMENT), match matters, create
#   Document rows, enqueue OCR, mark the ledger row processed.

# IslemSonucKod for "Daha Önce İndirilmiş Evrak" (already downloaded).
_ETEBS_ALREADY_DOWNLOADED = "005"


def _etebs_raw_key(firm_id: uuid.UUID, evrak_no: str, part_index: int) -> str:
    """Deterministic storage key for a raw tebliğ part (ADR-0012).

    Part 0's key is the sentinel the duplicate check probes. Extra parts
    of a multi-part evrak (üst yazı + ekler) get indexed keys.
    """
    if part_index == 0:
        return f"etebs/{firm_id}/{evrak_no}.pdf"
    return f"etebs/{firm_id}/{evrak_no}.{part_index}.pdf"


def _notification_metadata(notif) -> dict:
    """The full ETEBSNotification fields stored in the ledger's
    source_metadata (Phase 1) and copied to documents.extracted_data
    (Phase 2)."""
    return {
        "evrak_no": notif.evrak_no,
        "dosya_no": notif.dosya_no,
        "dosya_turu": notif.dosya_turu,
        "belge_aciklamasi": notif.belge_aciklamasi,
        "ilgili_vekil": notif.ilgili_vekil,
        "teblig_tarihi": notif.teblig_tarihi.isoformat(),
        "uygulama_konma_tarihi": notif.uygulama_konma_tarihi.isoformat(),
        "belge_tarihi": notif.belge_tarihi.isoformat(),
        "tebellugeden": notif.tebellugeden,
    }


def _find_or_create_file(
    db: Session, firm_id: uuid.UUID, application_no: str, ip_type: str | None = None
) -> PatentFile:
    """Match a tebliğ's dosya_no to an existing patent_files row by
    application_no, or create a stub matter if none exists. When creating,
    ip_type is set from the ETEBS DOSYA_TURU mapping (ADR-0008). Existing
    matters are NOT updated — overwriting ip_type silently is worse than
    leaving it as the user set it.

    If a Marksoft matter cache row (ADR-0010 / spec 026) matches the
    application_no, its metadata (title, applicant, ip_type) is used when
    creating a new PatentFile — so the matter is populated from Marksoft
    data rather than being an empty stub.
    """
    existing = db.query(PatentFile).filter_by(application_no=application_no).first()
    if existing:
        return existing

    # Consult the Marksoft matter cache (ADR-0010 / spec 026).
    marksoft = (
        db.query(MarksoftMatter)
        .filter_by(firm_id=firm_id, application_no=application_no)
        .first()
    )

    file = PatentFile(
        id=uuid.uuid4(),
        firm_id=firm_id,
        application_no=application_no,
        status="active",
        ip_type=marksoft.ip_type if marksoft else ip_type,
        title=marksoft.title if marksoft else None,
        applicant=marksoft.applicant if marksoft else None,
    )
    db.add(file)
    db.flush()
    return file


def _ledger_entry(
    db: Session, firm_id: uuid.UUID, evrak_no: str
) -> EtebsDownload | None:
    """Look up the per-evrak download ledger row. This — not
    documents.extracted_data — is the duplicate check (ADR-0012)."""
    return db.query(EtebsDownload).filter_by(firm_id=firm_id, evrak_no=evrak_no).first()


def _persist_ledger_from_local_blobs(db: Session, firm_id: uuid.UUID, notif) -> str:
    """Write a 'downloaded' ledger row for raw blobs that are already in
    storage — a previous run downloaded them but crashed before the ledger
    commit, so the bytes are reused and DOWNLOAD_DOCUMENT is NOT called
    again (ADR-0012). Commits per evrak."""
    raw_parts: list[bytes] = []
    i = 0
    while True:
        key = _etebs_raw_key(firm_id, notif.evrak_no, i)
        if not _storage.exists(key):
            break
        raw_parts.append(_storage.get(key))
        i += 1

    metadata = _notification_metadata(notif)
    metadata["part_count"] = len(raw_parts)
    # Part descriptions live only in the download response, which we
    # deliberately did not re-fetch; Phase 2 falls back to the
    # notification's belge_aciklamasi.
    metadata["part_descriptions"] = []

    db.add(
        EtebsDownload(
            id=uuid.uuid4(),
            firm_id=firm_id,
            evrak_no=notif.evrak_no,
            dosya_no=notif.dosya_no,
            raw_storage_key=_etebs_raw_key(firm_id, notif.evrak_no, 0),
            raw_response_hash=hashlib.sha256(b"".join(raw_parts)).hexdigest(),
            downloaded_at=datetime.now(UTC),
            status="downloaded",
            source_metadata=metadata,
        )
    )
    db.commit()  # per evrak (ADR-0012 rule 4)
    logger.info("ETEBS: reused local raw blob for %s (no re-download)", notif.evrak_no)
    return "reused"


def _fetch_and_persist_one(db: Session, firm_id: uuid.UUID, token: str, notif) -> str:
    """Phase 1 for a single evrak: download at most once, persist raw
    bytes + ledger row, commit. Returns the outcome for the summary:
    'downloaded' | 'reused' | 'skipped' | 'failed'."""
    if _ledger_entry(db, firm_id, notif.evrak_no) is not None:
        logger.debug("ETEBS: skipping %s — ledger row exists", notif.evrak_no)
        return "skipped"

    part0_key = _etebs_raw_key(firm_id, notif.evrak_no, 0)
    if _storage.exists(part0_key):
        # Crash window from a previous run: bytes were persisted but the
        # ledger row was not. Reuse them; never re-download.
        return _persist_ledger_from_local_blobs(db, firm_id, notif)

    try:
        parts = asyncio.run(_fetch_document(token, notif.evrak_no))
    except ETEBSError as exc:
        if exc.code != _ETEBS_ALREADY_DOWNLOADED:
            raise
        if _storage.exists(part0_key):
            # 005 but we have the bytes (e.g. written by a concurrent or
            # crashed run after the exists-check above): "already have
            # it", not an error (ADR-0012 rule 5).
            return _persist_ledger_from_local_blobs(db, firm_id, notif)
        # 005 with no local copy is a true loss event: log loudly and mark
        # the ledger failed for manual recovery. The legal copy is safe in
        # the firm's ETEBS mailbox — the operator downloads it from the
        # ETEBS UI and uploads the PDF by hand.
        logger.error(
            "ETEBS 005 (already downloaded) for %s but no local blob exists — "
            "marking ledger failed; recover manually from the ETEBS UI",
            notif.evrak_no,
        )
        db.add(
            EtebsDownload(
                id=uuid.uuid4(),
                firm_id=firm_id,
                evrak_no=notif.evrak_no,
                dosya_no=notif.dosya_no,
                status="failed",
                source_metadata=_notification_metadata(notif),
            )
        )
        db.commit()
        return "failed"

    if not parts:
        # No attachments and no error code — nothing to persist. No ledger
        # row, so the next pull tries this evrak again.
        logger.warning("ETEBS: no parts for %s", notif.evrak_no)
        return "failed"

    raw_parts: list[bytes] = []
    for i, part in enumerate(parts):
        pdf_bytes = base64.b64decode(part.base64_content)
        _storage.save(_etebs_raw_key(firm_id, notif.evrak_no, i), pdf_bytes)
        raw_parts.append(pdf_bytes)

    metadata = _notification_metadata(notif)
    metadata["part_count"] = len(parts)
    metadata["part_descriptions"] = [p.belge_aciklamasi for p in parts]

    db.add(
        EtebsDownload(
            id=uuid.uuid4(),
            firm_id=firm_id,
            evrak_no=notif.evrak_no,
            dosya_no=notif.dosya_no,
            raw_storage_key=part0_key,
            raw_response_hash=hashlib.sha256(b"".join(raw_parts)).hexdigest(),
            downloaded_at=datetime.now(UTC),
            status="downloaded",
            source_metadata=metadata,
        )
    )
    db.commit()  # per evrak (ADR-0012 rule 4): a crash mid-batch loses nothing already downloaded
    return "downloaded"


@procrastinate_app.task(queue="ocr_high", retry=0)  # at-most-once (ADR-0012 rule 3)
def fetch_and_persist_etebs(firm_id: str) -> None:
    """Phase 1 (ADR-0012): fetch daily notifications, download each new
    evrak at most once, persist raw bytes + ledger row, commit per evrak,
    then defer Phase 2.

    Never auto-retried: DOWNLOAD_DOCUMENT is one-shot per evrak. The
    operator re-triggers the pull; the ledger + storage guards make
    re-runs safe.

    The ETEBS token is firm-specific (spec 025): the firm's `etebs_token`
    column first, `settings.etebs_token` env var as fallback.
    """
    fid = uuid.UUID(firm_id)
    db = _get_worker_session(fid)
    downloaded = reused = skipped = failed = 0
    try:
        # Read the firm's token column, falling back to env var.
        firm = db.get_one(Firm, fid)
        token = firm.etebs_token or settings.etebs_token
        if not token:
            logger.warning(
                "ETEBS pull requested but no token configured for firm %s", firm_id
            )
            return

        notifications = asyncio.run(_fetch_notifications(token))
        logger.info("ETEBS: %d notifications for firm %s", len(notifications), firm_id)

        for notif in notifications:
            outcome = _fetch_and_persist_one(db, fid, token, notif)
            if outcome == "downloaded":
                downloaded += 1
            elif outcome == "reused":
                reused += 1
            elif outcome == "skipped":
                skipped += 1
            else:
                failed += 1

        # Record the pull summary as an audit event for the status
        # endpoint (GET /etebs/status reads the latest etebs.pull event).
        record_audit(
            db,
            firm_id=fid,
            actor=None,
            action="etebs.pull",
            target_type="firm",
            target_id=fid,
            metadata={
                "ingested": downloaded + reused,
                "skipped": skipped,
                "failed": failed,
                "downloaded": downloaded,
                "reused": reused,
            },
        )
        db.commit()
        logger.info(
            "ETEBS fetch complete: %d downloaded, %d reused, %d skipped, %d failed",
            downloaded,
            reused,
            skipped,
            failed,
        )
    except ETEBSTokenExpiredError:
        db.rollback()
        logger.error("ETEBS token expired or invalid — admin must obtain a new token")
        raise
    except Exception:
        db.rollback()
        logger.exception("ETEBS fetch+persist failed")
        raise
    finally:
        db.close()
        # Phase 2 picks up every 'downloaded' ledger row, including any
        # left over from a run that crashed between the phases — so defer
        # even when this run raised or had nothing new. A defer failure
        # here must not mask the outcome above.
        try:
            process_etebs_downloads.configure(
                queue="ocr_high",
                lock=f"etebs_process_{firm_id}",
            ).defer(firm_id=firm_id)
        except Exception:
            logger.exception(
                "Failed to defer process_etebs_downloads for firm %s", firm_id
            )


@procrastinate_app.task(
    queue="ocr_high", retry=2
)  # freely retryable: reads only local storage + DB
def process_etebs_downloads(firm_id: str) -> None:
    """Phase 2 (ADR-0012): for each ledger row with status='downloaded',
    read raw bytes from storage (NEVER calls DOWNLOAD_DOCUMENT), match
    dosya_no → matter, create Document rows, enqueue OCR, record audit,
    set status='processed'. Commits per ledger row."""
    fid = uuid.UUID(firm_id)
    db = _get_worker_session(fid)
    try:
        rows = (
            db.query(EtebsDownload)
            .filter_by(firm_id=fid, status="downloaded")
            .order_by(EtebsDownload.created_at)
            .all()
        )
        for row in rows:
            _process_one_download(db, fid, row)
            db.commit()  # per ledger row: a crash mid-batch reprocesses only what's left
        if rows:
            logger.info(
                "ETEBS process complete: %d ledger row(s) for firm %s",
                len(rows),
                firm_id,
            )
    except Exception:
        db.rollback()
        logger.exception("ETEBS process phase failed")
        raise
    finally:
        db.close()


def _process_one_download(db: Session, firm_id: uuid.UUID, row: EtebsDownload) -> None:
    """Create Document rows from one ledger row's persisted raw blobs.

    Idempotent: a retry after a crash mid-row skips Document rows whose
    storage_key already exists, then still marks the ledger row processed.
    """
    metadata = row.source_metadata or {}
    part_count = int(metadata.get("part_count") or 1)
    part_descriptions = metadata.get("part_descriptions") or []
    dosya_turu = metadata.get("dosya_turu") or ""

    keys = [_etebs_raw_key(firm_id, row.evrak_no, i) for i in range(part_count)]
    if not all(_storage.exists(k) for k in keys):
        # The ledger says downloaded but the bytes are gone — nothing
        # Phase 2 can do; retrying won't help. Manual recovery (the legal
        # copy is in the firm's ETEBS mailbox).
        logger.error(
            "ETEBS raw blob(s) missing for %s — marking ledger failed; recover manually",
            row.evrak_no,
        )
        row.status = "failed"
        return

    file = _find_or_create_file(
        db, firm_id, row.dosya_no, map_dosya_turu(dosya_turu) if dosya_turu else None
    )

    for i, storage_key in enumerate(keys):
        # The raw blob written in Phase 1 IS the document's storage key —
        # no copy (spec 019 document storage contract).
        existing = (
            db.query(Document.id)
            .filter_by(firm_id=firm_id, storage_key=storage_key)
            .first()
        )
        if existing is not None:
            logger.debug(
                "ETEBS: document for %s part %d already exists — skipping",
                row.evrak_no,
                i,
            )
            continue

        doc = Document(
            id=uuid.uuid4(),
            firm_id=firm_id,
            file_id=file.id,
            document_type="tebligat",
            original_filename=(
                f"{row.evrak_no}.pdf" if part_count == 1 else f"{row.evrak_no}_{i}.pdf"
            ),
            storage_key=storage_key,
            uploaded_by=None,  # system-ingested, not a user upload
            processed_status="pending",
            extracted_data={
                **_notification_metadata_from_ledger(metadata),
                "part_index": i,
                "part_description": (
                    part_descriptions[i]
                    if i < len(part_descriptions)
                    else metadata.get("belge_aciklamasi", "")
                ),
                "source": "etebs",
            },
        )
        db.add(doc)
        db.flush()

        # Enqueue OCR for this document.
        process_document_ocr.configure(
            queue="ocr_high",
            lock="document_" + str(doc.id),
        ).defer(
            document_id=str(doc.id),
            firm_id=str(firm_id),
        )

        record_audit(
            db,
            firm_id=firm_id,
            actor=None,
            action="etebs.ingest",
            target_type="document",
            target_id=doc.id,
            metadata={
                "evrak_no": row.evrak_no,
                "dosya_no": row.dosya_no,
                "dosya_turu": dosya_turu,
                "file_id": str(file.id),
                "part_index": i,
            },
        )

    row.status = "processed"

    # Client email automation (spec 027): if the matter has a linked
    # client portal user, auto-generate a draft email notifying them of
    # the tebliğ. The email is queued (not sent) for attorney review.
    if file.client_user_id:
        _generate_client_tebligat_email(db, firm_id, row, file)


def _notification_metadata_from_ledger(metadata: dict) -> dict:
    """Copy the ETEBS notification fields from the ledger's
    source_metadata into documents.extracted_data (spec 019)."""
    keys = (
        "evrak_no",
        "dosya_no",
        "dosya_turu",
        "belge_aciklamasi",
        "ilgili_vekil",
        "teblig_tarihi",
        "uygulama_konma_tarihi",
        "belge_tarihi",
        "tebellugeden",
    )
    return {k: metadata.get(k) for k in keys if metadata.get(k) is not None}


def _generate_client_tebligat_email(
    db: Session, firm_id: uuid.UUID, row: EtebsDownload, file: PatentFile
) -> None:
    """Auto-generate a queued draft email to the client notifying them of
    a tebliğ (spec 027). The email is queued (not sent) for attorney review.

    Deduplication: checks the emails table for an existing email with the
    same evrak_no and template_key. Skips if one exists (task retry safe).
    """
    from app.email import send_email
    from app.email_templates import render_template
    from app.models import Firm, User

    # Deduplication: skip if an email for this evrak_no + template already exists.
    existing = db.execute(
        text(
            "SELECT 1 FROM emails "
            "WHERE metadata->>'evrak_no' = :evrak_no "
            "AND template_key = 'tebligat_client_notify' "
            "LIMIT 1"
        ),
        {"evrak_no": row.evrak_no},
    ).first()
    if existing is not None:
        logger.debug(
            "Client tebliğ email already exists for %s — skipping", row.evrak_no
        )
        return

    client = db.get_one(User, file.client_user_id)
    firm = db.get_one(Firm, firm_id)
    metadata = row.source_metadata or {}

    subject, body, html_body = render_template(
        "tebligat_client_notify",
        client_name=client.email.split("@")[0],
        application_no=file.application_no,
        evrak_no=row.evrak_no,
        teblig_tarihi=metadata.get("teblig_tarihi", "—"),
        belge_aciklamasi=metadata.get("belge_aciklamasi", "—"),
        firm_name=firm.name,
    )

    send_email(
        db,
        firm_id=firm_id,
        to_address=client.email,
        subject=subject,
        body=body,
        html_body=html_body,
        template_key="tebligat_client_notify",
        metadata={
            "evrak_no": row.evrak_no,
            "dosya_no": row.dosya_no,
            "file_id": str(file.id),
            "application_no": file.application_no,
        },
    )
    record_audit(
        db,
        firm_id=firm_id,
        actor=None,
        action="tebligat.email_draft",
        target_type="email",
        metadata={
            "evrak_no": row.evrak_no,
            "file_id": str(file.id),
            "client_user_id": str(client.id),
        },
    )
    logger.info(
        "Generated client tebliğ email draft for %s → %s",
        row.evrak_no,
        client.email,
    )


async def _fetch_notifications(token: str) -> list:
    """Fetch daily notifications from ETEBS."""

    async with ETEBSClient(token, base_url=settings.etebs_base_url) as client:
        return await client.get_daily_notifications()


async def _fetch_document(token: str, evrak_no: str) -> list:
    """Download a specific tebliğ document from ETEBS."""
    async with ETEBSClient(token, base_url=settings.etebs_base_url) as client:
        return await client.download_document(evrak_no)


# --- Outbound email (spec 020 / ADR-0009) ---


@procrastinate_app.task(queue="email", retry=2)
def send_email_task(email_id: str, firm_id: str) -> None:
    """Load an Email row, connect to SMTP, send, update status.

    On 4xx SMTP response: re-raise for Procrastinate retry (up to 2).
    On 5xx SMTP response: mark as failed, do not retry.
    On missing smtp_host: mark as skipped, log warning.

    Sets `app.firm_id` for RLS before loading the Email row (ADR-0004).
    """
    db = _get_worker_session(uuid.UUID(firm_id))
    try:
        email = db.get_one(Email, uuid.UUID(email_id))
        if email.status != "queued":
            logger.warning(
                "Email %s is not queued (status=%s) — skipping", email_id, email.status
            )
            return

        message_id, error = asyncio.run(_smtp_send(email, db))

        if error is None and message_id is None:
            # smtp_host not configured — skip, not fail.
            email.status = "skipped"
            _record_email_audit(
                db, firm_id=uuid.UUID(firm_id), email=email, action="email.skip"
            )
        elif error is None:
            email.status = "sent"
            email.smtp_message_id = message_id
            email.sent_at = datetime.now(UTC)
            _record_email_audit(
                db, firm_id=uuid.UUID(firm_id), email=email, action="email.send"
            )
        else:
            # Check if it's a permanent (5xx) or transient (4xx) failure.
            # aiosmtplib.SMTPResponseException was caught in _smtp_send and
            # stringified as "SMTP {code}: {message}". Parse the code.
            is_permanent = error.startswith("SMTP 5")
            email.smtp_error = error
            if is_permanent:
                email.status = "failed"
                _record_email_audit(
                    db, firm_id=uuid.UUID(firm_id), email=email, action="email.fail"
                )
            else:
                # Transient — let Procrastinate retry by re-raising.
                db.rollback()
                raise Exception(error)

        db.commit()
    except Exception:
        db.rollback()
        db.execute(_SET_FIRM_ID, {"fid": str(firm_id)})
        email = db.get_one(Email, email_id)
        email.status = "failed"
        db.commit()
        raise
    finally:
        db.close()


# --- Outbound SMS (ADR-0016 / iletiMerkezi) ---


@procrastinate_app.task(queue="email", retry=2)
def send_sms_task(sms_id: str, firm_id: str) -> None:
    """Load an SmsMessage row, call iletiMerkezi API, update status.

    On success: status='sent', provider_message_id set.
    On failure: status='failed', provider_error set.
    On missing SMS config: status='skipped'.

    Sets `app.firm_id` for RLS before loading the SmsMessage row (ADR-0004).
    """
    db = _get_worker_session(uuid.UUID(firm_id))
    try:
        sms = db.get_one(SmsMessage, uuid.UUID(sms_id))
        if sms.status != "queued":
            logger.warning(
                "SMS %s is not queued (status=%s) — skipping", sms_id, sms.status
            )
            return

        creds = _resolve_sms_credentials(db, uuid.UUID(firm_id))
        if creds is None:
            sms.status = "skipped"
            _record_sms_audit(
                db, firm_id=uuid.UUID(firm_id), sms=sms, action="sms.skip"
            )
            db.commit()
            return

        api_key, api_hash, sender_id = creds
        message_id, error = asyncio.run(
            _iletimerkezi_send(sms, api_key, api_hash, sender_id)
        )

        if error is None:
            sms.status = "sent"
            sms.provider_message_id = message_id
            sms.sent_at = datetime.now(UTC)
            _record_sms_audit(
                db, firm_id=uuid.UUID(firm_id), sms=sms, action="sms.send"
            )
        else:
            sms.provider_error = error
            sms.status = "failed"
            _record_sms_audit(
                db, firm_id=uuid.UUID(firm_id), sms=sms, action="sms.fail"
            )

        db.commit()
    except Exception:
        db.rollback()
        db.execute(_SET_FIRM_ID, {"fid": str(firm_id)})
        sms = db.get_one(SmsMessage, sms_id)
        sms.status = "failed"
        db.commit()
        raise
    finally:
        db.close()


# --- Deadline reminder engine (spec 021) ---


@procrastinate_app.task(queue="email", retry=1)
def send_deadline_reminders(firm_id: str | None = None) -> None:
    """Daily reminder scan. If firm_id is None, runs for all firms.
    If firm_id is provided, runs for that firm only.

    For each firm:
    1. Set app.firm_id for RLS.
    2. Query deadlines needing reminders today.
    3. For each candidate: render template, call send_email for each
       recipient, record reminder level in emails.metadata.
    4. Send SMS for levels in sms_reminder_levels and overdue deadlines
       (ADR-0016).
    5. Update deadline.reminder_sent = True after the first reminder.
    """
    from app.email import send_email
    from app.email_templates import render_template
    from app.models import Firm
    from app.reminders import (
        _sms_already_sent,
        build_reminder_context,
        find_deadlines_for_reminder,
        get_recipient_addresses,
        get_recipient_phones,
        get_reminder_days,
        get_sms_reminder_levels,
    )
    from app.sms import send_sms

    firm_ids = _get_all_firm_ids() if firm_id is None else [uuid.UUID(firm_id)]
    today = datetime.now(UTC).date()

    for fid in firm_ids:
        db = _get_worker_session(fid)
        try:
            # Per-firm reminder cadence (spec 038): read the firm's columns,
            # falling back to global env vars when NULL.
            firm = db.get_one(Firm, fid)
            reminder_days = get_reminder_days(firm)
            sms_levels = get_sms_reminder_levels(firm)
            candidates = find_deadlines_for_reminder(db, today, reminder_days)
            if not candidates:
                continue

            recipients = get_recipient_addresses(db, fid)
            if not recipients:
                logger.warning("No recipients for firm %s — skipping reminders", fid)
                continue

            phones = get_recipient_phones(db, fid)

            sent_count = 0
            for candidate in candidates:
                template_key = (
                    "deadline_overdue" if candidate.is_overdue else "deadline_reminder"
                )
                context = build_reminder_context(candidate)
                subject, body, html_body = render_template(template_key, **context)

                for recipient in recipients:
                    send_email(
                        db,
                        firm_id=fid,
                        to_address=recipient,
                        subject=subject,
                        body=body,
                        html_body=html_body,
                        template_key=template_key,
                        metadata={
                            "deadline_id": str(candidate.deadline.id),
                            "reminder_level": candidate.reminder_level,
                            "days_until_due": candidate.days_until_due,
                            "file_id": str(candidate.file.id),
                            "application_no": candidate.file.application_no,
                        },
                    )

                # SMS: send for levels in sms_reminder_levels and for
                # overdue deadlines (ADR-0016).
                should_send_sms = (
                    (candidate.is_overdue or candidate.reminder_level in sms_levels)
                    and phones
                    and not _sms_already_sent(
                        db, candidate.deadline.id, candidate.reminder_level
                    )
                )

                if should_send_sms:
                    sms_body = (
                        f"{candidate.file.application_no} - {candidate.deadline.deadline_type} "
                        f"surei {candidate.deadline.due_date.isoformat()}"
                    )
                    if candidate.is_overdue:
                        sms_body += f" (GECIKTI {-candidate.days_until_due} gun)"
                    else:
                        sms_body += f" ({candidate.days_until_due} gun kaldi)"

                    for phone in phones:
                        send_sms(
                            db,
                            firm_id=fid,
                            to_phone=phone,
                            body=sms_body,
                            template_key=template_key,
                            metadata={
                                "deadline_id": str(candidate.deadline.id),
                                "reminder_level": candidate.reminder_level,
                                "days_until_due": candidate.days_until_due,
                                "file_id": str(candidate.file.id),
                                "application_no": candidate.file.application_no,
                            },
                        )

                # Mark the deadline as having had a reminder sent.
                candidate.deadline.reminder_sent = True

                # Record a deadline.reminder audit event.
                record_audit(
                    db,
                    firm_id=fid,
                    actor=None,
                    action="deadline.reminder",
                    target_type="deadline",
                    target_id=candidate.deadline.id,
                    metadata={
                        "reminder_level": candidate.reminder_level,
                        "days_until_due": candidate.days_until_due,
                    },
                )

                # Zero-miss escalation audit trail (spec 028): record a
                # distinct deadline.escalated event for overdue deadlines,
                # deduplicated by deadline_id + reminder_level.
                if candidate.is_overdue and not _escalation_already_recorded(
                    db, candidate.deadline.id, candidate.reminder_level
                ):
                    record_audit(
                        db,
                        firm_id=fid,
                        actor=None,
                        action="deadline.escalated",
                        target_type="deadline",
                        target_id=candidate.deadline.id,
                        metadata={
                            "reminder_level": candidate.reminder_level,
                            "days_until_due": candidate.days_until_due,
                            "deadline_type": candidate.deadline.deadline_type,
                            "application_no": candidate.file.application_no,
                        },
                    )

                sent_count += 1

            db.commit()
            logger.info("Sent %d reminder(s) for firm %s", sent_count, fid)
        except Exception:
            db.rollback()
            logger.exception("Reminder scan failed for firm %s", fid)
            raise
        finally:
            db.close()


def _get_all_firm_ids() -> list[uuid.UUID]:
    """Get all firm IDs for the daily scan. Uses a fresh session without
    RLS (firms table is not tenant-scoped)."""
    from app.core.database import engine

    db = Session(engine)
    try:
        rows = db.query(Firm.id).all()
        return [r[0] for r in rows]
    finally:
        db.close()


def _escalation_already_recorded(
    db: Session, deadline_id: uuid.UUID, reminder_level: int
) -> bool:
    """Check whether a deadline.escalated audit event already exists for
    this deadline at this reminder level (spec 028 deduplication).

    Prevents duplicate escalation events on task retries.
    """
    result = db.execute(
        text(
            "SELECT 1 FROM audit_events "
            "WHERE action = 'deadline.escalated' "
            "AND target_id = :deadline_id "
            "AND metadata->>'reminder_level' = :reminder_level "
            "LIMIT 1"
        ),
        {
            "deadline_id": str(deadline_id),
            "reminder_level": str(reminder_level),
        },
    )
    return result.first() is not None


# --- Prior-art search (spec 033 / ADR-0017 + ADR-0018) ---


def _simple_keyword_extract(text: str, top_n: int = 10) -> list[str]:
    """Simple TF-based keyword extraction when AI is disabled.

    Splits by punctuation/whitespace, removes common Turkish + English
    stop words, returns top_n by frequency.
    """
    import re
    from collections import Counter

    stop_words = {
        "ve", "bir", "bu", "ile", "için", "gibi", "kadar", "ancak",
        "the", "a", "an", "and", "or", "of", "to", "in", "for", "with",
        "by", "is", "are", "was", "were", "be", "been", "being",
        "have", "has", "had", "do", "does", "did", "will", "would",
        "could", "should", "may", "might", "shall", "can",
        "bu", "şu", "o", "ben", "sen", "biz", "siz", "onlar",
        "benim", "senin", "bizim", "sizin", "onların",
        "de", "da", "ki", "mi", "mı", "mu", "mü",
    }
    words = re.findall(r"[a-zA-ZçğıöşüÇĞİÖŞÜ]{3,}", text.lower())
    filtered = [w for w in words if w not in stop_words]
    return [w for w, _ in Counter(filtered).most_common(top_n)]


def _espacenet_url(publication_number: str) -> str:
    """Construct an Espacenet URL from a BigQuery publication_number."""
    return f"https://worldwide.espacenet.com/patent/search?q={publication_number}"


@procrastinate_app.task(queue="ai_draft", retry=0)
def sync_patent_corpus(limit: int | None = None) -> None:
    """Sync the TR patent corpus from Google BigQuery (ADR-0017).

    1. Fetch TR patents from BigQuery (optionally limited by `limit` for
       testing/initial partial loads).
    2. Upsert into patent_corpus (ON CONFLICT publication_number UPDATE).
    3. For new/updated rows without embedding: batch embed with BGE-M3.

    Uses a non-RLS session (patent_corpus is global, not tenant-scoped).
    """
    from datetime import UTC, datetime

    from app.bigquery import PatentBigQueryClient
    from app.embeddings import embed_batch

    db = Session(engine)  # no RLS — global table
    try:
        client = PatentBigQueryClient()
        rows = client.fetch_patents(limit=limit)
        logger.info("BigQuery returned %d TR patents", len(rows))

        # Find which rows need embedding
        to_embed: list[tuple[int, str]] = []
        now = datetime.now(UTC)

        for row_data in rows:
            pub_num = row_data["publication_number"]
            existing = (
                db.query(PatentCorpus)
                .filter(PatentCorpus.publication_number == pub_num)
                .first()
            )
            text_to_embed = (row_data["title"] or "") + " " + (row_data["abstract"] or "")
            text_to_embed = text_to_embed.strip()

            if existing:
                # Update bibliographic data
                for key, val in row_data.items():
                    setattr(existing, key, val)
                existing.corpus_synced_at = now
                if not existing.embedded_at and text_to_embed:
                    to_embed.append((existing.id, text_to_embed))
            else:
                # Insert new — embedding will be set after
                corpus_row = PatentCorpus(
                    embedding=[0.0] * 1024,  # placeholder, replaced after embedding
                    **row_data,
                )
                corpus_row.corpus_synced_at = now
                db.add(corpus_row)
                db.flush()
                if text_to_embed:
                    to_embed.append((corpus_row.id, text_to_embed))

        db.commit()
        logger.info("Upserted %d corpus rows, %d need embedding", len(rows), len(to_embed))

        # Batch embed
        if to_embed:
            import asyncio

            ids = [r[0] for r in to_embed]
            texts = [r[1] for r in to_embed]
            embeddings = asyncio.run(embed_batch(texts))

            for row_id, embedding in zip(ids, embeddings, strict=True):
                db.query(PatentCorpus).filter(PatentCorpus.id == row_id).update(
                    {"embedding": embedding, "embedded_at": now}
                )
            db.commit()
            logger.info("Embedded %d corpus rows", len(to_embed))

    except Exception:
        db.rollback()
        logger.exception("Corpus sync failed")
        raise
    finally:
        db.close()


@procrastinate_app.task(queue="ai_draft", retry=2)
def run_prior_art_search(search_id: str, firm_id: str) -> None:
    """Run a prior-art search in the background (spec 033).

    1. If firms.external_ai_allowed: call LLM to extract keywords/classes,
       embed query_text with BGE-M3. Else: simple keyword extraction, no
       embedding.
    2. If embedding available: pgvector cosine similarity search (top 50,
       min 0.5). Else: keyword fallback (SQL ILIKE).
    3. Store results in prior_art_results.
    4. If AI allowed: LLM novelty risk summary (Turkish).
    5. Set status='completed'. On failure: status='failed' with error.
    """
    import asyncio
    import json

    from pgvector.sqlalchemy import Vector

    fid = uuid.UUID(firm_id)
    sid = uuid.UUID(search_id)
    db = _get_worker_session(fid)
    try:
        search = db.get_one(PriorArtSearch, sid)
        firm = db.get_one(Firm, fid)
        ai_allowed = firm.external_ai_allowed

        # Step 1: keyword extraction + embedding
        keywords: list[str] = []
        classes: list[str] = []
        query_embedding: list[float] | None = None

        if ai_allowed and settings.openrouter_api_key:
            # LLM keyword/class extraction
            try:
                prompt = (
                    "You are a patent search assistant. Extract search keywords "
                    "and suggest CPC/IPC classification codes from the following "
                    'invention disclosure. Return JSON: {"keywords": [...], '
                    '"cpc_classes": [...], "ipc_classes": [...]}.\n'
                    "Do not invent classifications not supported by the text.\n"
                    f"Disclosure: {search.query_text}"
                )
                text_output, _ = asyncio.run(generate(prompt))
                # Try to parse JSON from the LLM output
                try:
                    parsed = json.loads(text_output)
                    keywords = parsed.get("keywords", [])
                    classes = parsed.get("cpc_classes", []) + parsed.get("ipc_classes", [])
                except (json.JSONDecodeError, KeyError):
                    keywords = _simple_keyword_extract(search.query_text)
            except Exception as exc:
                logger.warning("LLM keyword extraction failed: %s", exc)
                keywords = _simple_keyword_extract(search.query_text)

            # BGE-M3 embedding
            try:
                from app.embeddings import embed_text
                query_embedding = asyncio.run(embed_text(search.query_text))
            except Exception as exc:
                logger.warning("Query embedding failed: %s", exc)
        else:
            keywords = _simple_keyword_extract(search.query_text)

        search.extracted_keywords = keywords
        search.extracted_classes = classes
        if query_embedding:
            search.query_embedding = query_embedding
        db.flush()

        # Step 2: search
        results_data: list[tuple[PatentCorpus, float]] = []

        if query_embedding:
            # pgvector cosine similarity search
            from sqlalchemy import select

            stmt = (
                select(PatentCorpus, PatentCorpus.embedding.cosine_distance(query_embedding).label("distance"))
                .order_by("distance")
                .limit(50)
            )
            rows = db.execute(stmt).all()
            for corpus_row, distance in rows:
                similarity = 1.0 - distance  # cosine distance → similarity
                if similarity >= 0.5:
                    results_data.append((corpus_row, similarity))
        else:
            # Keyword fallback: ILIKE on title/abstract
            if keywords:
                from sqlalchemy import or_

                conditions = []
                for kw in keywords[:5]:  # top 5 keywords
                    conditions.append(PatentCorpus.title.ilike(f"%{kw}%"))
                    conditions.append(PatentCorpus.abstract.ilike(f"%{kw}%"))
                corpus_rows = (
                    db.query(PatentCorpus)
                    .filter(or_(*conditions))
                    .limit(50)
                    .all()
                )
                for i, cr in enumerate(corpus_rows):
                    results_data.append((cr, 1.0 - i * 0.01))  # decreasing score

        # Step 3: store results
        # Deduplicate by family_id — keep first per family
        seen_families: set[str] = set()
        rank = 0
        for corpus_row, similarity in results_data:
            fam = corpus_row.family_id or ""
            if fam and fam in seen_families:
                continue
            if fam:
                seen_families.add(fam)
            rank += 1
            result = PriorArtResult(
                firm_id=fid,
                search_id=sid,
                corpus_id=corpus_row.id,
                similarity_score=round(similarity, 4),
                title=corpus_row.title,
                abstract=corpus_row.abstract,
                applicants=corpus_row.applicants,
                inventors=corpus_row.inventors,
                ipc_classes=corpus_row.ipc_classes,
                cpc_classes=corpus_row.cpc_classes,
                filing_date=corpus_row.filing_date,
                publication_date=corpus_row.publication_date,
                priority_date=corpus_row.priority_date,
                family_id=corpus_row.family_id,
                url=_espacenet_url(corpus_row.publication_number),
                rank=rank,
            )
            db.add(result)

        search.result_count = rank

        # Step 4: novelty risk summary
        if ai_allowed and settings.openrouter_api_key and results_data:
            try:
                top_results = results_data[:10]
                results_text = "\n".join(
                    f"- {r[0].title} (applicant: {', '.join(r[0].applicants[:2])})"
                    for r in top_results
                )
                prompt = (
                    "You are a patent search assistant. Given the invention "
                    "disclosure and the top prior-art results below, assess the "
                    'novelty risk. Return JSON: {"risk": "low"|"moderate"|"high", '
                    '"summary": "..."}.\n'
                    "The summary must be in Turkish, max 200 words, and must NOT "
                    "state a legal conclusion.\n"
                    f"Disclosure: {search.query_text}\n"
                    f"Results:\n{results_text}"
                )
                risk_output, _ = asyncio.run(generate(prompt))
                try:
                    parsed = json.loads(risk_output)
                    search.novelty_risk = parsed.get("risk")
                    search.risk_summary = parsed.get("summary")
                except (json.JSONDecodeError, KeyError):
                    pass
            except Exception as exc:
                logger.warning("Novelty risk assessment failed: %s", exc)

        # Step 5: complete
        search.status = "completed"
        search.completed_at = datetime.now(UTC)
        db.commit()

    except Exception as exc:
        db.rollback()
        db.execute(_SET_FIRM_ID, {"fid": str(firm_id)})
        search = db.get_one(PriorArtSearch, sid)
        search.status = "failed"
        search.error_message = str(exc)
        search.completed_at = datetime.now(UTC)
        db.commit()
        raise
    finally:
        db.close()


@procrastinate_app.task(queue="ai_draft", retry=2)
def suggest_classifications(
    file_id: str,
    firm_id: str,
    scheme: str,
    text: str,
    keep_rejected: bool,
) -> None:
    """Run CPC/IPC classification suggestion in the background (spec 034).

    1. If keep_rejected=False, delete previously rejected suggestions.
    2. Build a prompt with the invention text + scheme context.
    3. Call OpenRouter (settings.openrouter_text_model).
    4. Parse the LLM response into structured suggestions.
    5. Normalise each code to canonical format.
    6. Insert ClassificationSuggestion rows with status='pending'.
    """
    import asyncio
    import json

    from app.classification import normalise_classification_code

    fid = uuid.UUID(firm_id)
    pfid = uuid.UUID(file_id)
    db = _get_worker_session(fid)
    try:
        if not keep_rejected:
            db.query(ClassificationSuggestion).filter(
                ClassificationSuggestion.file_id == pfid,
                ClassificationSuggestion.firm_id == fid,
                ClassificationSuggestion.status == "rejected",
            ).delete(synchronize_session=False)
            db.flush()

        # Build prompt
        scheme_instruction = {
            "both": "Suggest both IPC and CPC classification codes.",
            "ipc": "Suggest IPC classification codes only.",
            "cpc": "Suggest CPC classification codes only.",
        }.get(scheme, "Suggest both IPC and CPC classification codes.")

        prompt = (
            "You are a patent classification assistant. Analyse the following "
            f"invention disclosure and suggest up to 5 candidate classification "
            f"codes. {scheme_instruction}\n\n"
            "For each code, provide:\n"
            '- "code": the full classification symbol (e.g. "C07D 203/02")\n'
            '- "title": a short human-readable title for the classification\n'
            '- "reasoning": one sentence in Turkish explaining why this code applies\n'
            '- "confidence": "high", "medium", or "low"\n'
            '- "scheme": "ipc" or "cpc"\n\n'
            "Return JSON: {\"suggestions\": [{\"code\": ..., \"title\": ..., "
            "\"reasoning\": ..., \"confidence\": ..., \"scheme\": ...}]}\n"
            "Do not invent classifications not supported by the text.\n\n"
            f"Invention disclosure:\n{text}"
        )

        try:
            text_output, _ = asyncio.run(generate(prompt))
            parsed = json.loads(text_output)
            raw_suggestions = parsed.get("suggestions", [])
        except (json.JSONDecodeError, KeyError, TypeError) as exc:
            logger.warning("Classification LLM response parse failed: %s", exc)
            raw_suggestions = []
        except Exception as exc:
            logger.warning("Classification LLM call failed: %s", exc)
            raise

        for raw in raw_suggestions:
            try:
                code = normalise_classification_code(raw.get("code", ""))
            except ValueError as exc:
                logger.warning("Skipping invalid code %r: %s", raw.get("code"), exc)
                continue

            suggestion_scheme = raw.get("scheme", "").lower()
            if scheme == "both":
                if suggestion_scheme not in ("ipc", "cpc"):
                    logger.warning("Skipping suggestion with invalid scheme: %r", suggestion_scheme)
                    continue
            elif scheme in ("ipc", "cpc"):
                suggestion_scheme = scheme

            confidence = raw.get("confidence", "low").lower()
            if confidence not in ("high", "medium", "low"):
                confidence = "low"

            suggestion = ClassificationSuggestion(
                firm_id=fid,
                file_id=pfid,
                scheme=suggestion_scheme,
                code=code,
                code_title=raw.get("title"),
                reasoning=raw.get("reasoning"),
                confidence=confidence,
                status="pending",
                model_used=settings.openrouter_text_model,
            )
            db.add(suggestion)

        db.commit()

    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@procrastinate_app.task(queue="ai_draft", retry=2)
def run_claim_comparison(comparison_id: str, firm_id: str) -> None:
    """Run claim comparison in the background (spec 035).

    Architecture: FiNE-Patents workflow (decompose → retrieve → reason)

    1. Load comparison + prior-art document OCR text.
    2. Decompose claim into elements via LLM.
    3. Single batched comparison call: all elements + prior-art text.
    4. Verify source snippets are actual substrings of the prior art.
    5. Create ClaimComparisonElement rows.
    6. Set status='completed'. On failure: status='failed'.
    """
    import asyncio
    import json

    fid = uuid.UUID(firm_id)
    cid = uuid.UUID(comparison_id)
    db = _get_worker_session(fid)
    try:
        comparison = db.get_one(ClaimComparison, cid)
        doc = db.get_one(Document, comparison.prior_art_document_id)
        prior_art_text = doc.ocr_text or ""

        if not prior_art_text.strip():
            comparison.status = "failed"
            comparison.error_message = "Prior-art document has no OCR text"
            comparison.completed_at = datetime.now(UTC)
            db.commit()
            return

        # Step 1: Decompose claim into elements
        decomp_prompt = (
            "You are a patent claim analysis assistant. Decompose the "
            "following patent claim into its constituent elements/"
            "limitations. Each element should be a distinct feature or "
            "component of the claim. Return JSON: "
            '{"elements": [{"text": "...", "order": 1}, ...]}\n\n'
            f"Claim text:\n{comparison.claim_text}"
        )

        try:
            decomp_output, _ = asyncio.run(generate(decomp_prompt))
            parsed = json.loads(decomp_output)
            elements = parsed.get("elements", [])
        except (json.JSONDecodeError, KeyError, TypeError) as exc:
            logger.warning("Claim decomposition failed: %s", exc)
            comparison.status = "failed"
            comparison.error_message = f"Decomposition failed: {exc}"
            comparison.completed_at = datetime.now(UTC)
            db.commit()
            return

        if not elements:
            comparison.status = "failed"
            comparison.error_message = "No elements decomposed from claim"
            comparison.completed_at = datetime.now(UTC)
            db.commit()
            return

        # Step 2: Single batched comparison call
        elements_json = json.dumps(
            [{"text": e.get("text", ""), "order": e.get("order", i + 1)}
             for i, e in enumerate(elements)],
            ensure_ascii=False,
        )

        compare_prompt = (
            "You are a patent claim comparison assistant. For each claim "
            "element, assess whether the prior-art document discloses it.\n\n"
            "For each element, return:\n"
            '- "order": the element order number\n'
            '- "verdict": "found", "not_found", or "partial"\n'
            '- "confidence": "high" (exact disclosure), "medium" (inferred), '
            '"low" (arguable/implicit)\n'
            '- "source_snippet": exact text from the prior art that discloses '
            'the element, or null if not_found\n'
            '- "reasoning": one sentence in Turkish explaining the verdict\n'
            '- "argument_opportunity": potential argument for the attorney '
            "in Turkish, or null\n\n"
            "CRITICAL: source_snippet must be EXACT text copied from the "
            "prior art. Do not paraphrase. If you cannot find exact text, "
            'set verdict to "not_found" and source_snippet to null.\n\n'
            f"Claim elements:\n{elements_json}\n\n"
            f"Prior-art document:\n{prior_art_text[:8000]}"
        )

        try:
            compare_output, _ = asyncio.run(generate(compare_prompt))
            parsed = json.loads(compare_output)
            results = parsed.get("results", parsed.get("elements", []))
        except (json.JSONDecodeError, KeyError, TypeError) as exc:
            logger.warning("Claim comparison failed: %s", exc)
            comparison.status = "failed"
            comparison.error_message = f"Comparison failed: {exc}"
            comparison.completed_at = datetime.now(UTC)
            db.commit()
            return

        # Step 3: Create elements with snippet verification
        for i, result in enumerate(results):
            element_text = ""
            for e in elements:
                if e.get("order") == result.get("order"):
                    element_text = e.get("text", "")
                    break
            if not element_text:
                element_text = result.get("element_text", elements[i].get("text", "") if i < len(elements) else "")

            verdict = result.get("verdict", "not_found")
            if verdict not in ("found", "not_found", "partial"):
                verdict = "not_found"

            confidence = result.get("confidence", "low")
            if confidence not in ("high", "medium", "low"):
                confidence = "low"

            snippet = result.get("source_snippet")
            # Verify snippet is an actual substring of the prior art
            if snippet and snippet.strip() and snippet.strip() in prior_art_text:
                source_snippet = snippet.strip()
            else:
                # Snippet is hallucinated or not found — strip it
                source_snippet = None
                if verdict == "found":
                    verdict = "partial"
                    confidence = "low"

            element = ClaimComparisonElement(
                firm_id=fid,
                comparison_id=cid,
                element_text=element_text,
                sort_order=i,
                verdict=verdict,
                confidence=confidence,
                source_snippet=source_snippet,
                reasoning=result.get("reasoning"),
                argument_opportunity=result.get("argument_opportunity"),
            )
            db.add(element)

        comparison.status = "completed"
        comparison.model_used = settings.openrouter_text_model
        comparison.completed_at = datetime.now(UTC)
        db.commit()

    except Exception as exc:
        db.rollback()
        db.execute(_SET_FIRM_ID, {"fid": str(firm_id)})
        comparison = db.get_one(ClaimComparison, cid)
        comparison.status = "failed"
        comparison.error_message = str(exc)
        comparison.completed_at = datetime.now(UTC)
        db.commit()
        raise
    finally:
        db.close()
