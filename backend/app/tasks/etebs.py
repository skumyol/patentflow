import asyncio
import base64
import hashlib
import logging
import uuid
from datetime import UTC, datetime

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.procrastinate import procrastinate_app
from app.email import send_email
from app.email_templates import render_template
from app.etebs import ETEBSError, ETEBSTokenExpiredError, map_dosya_turu
from app.models import Document, EtebsDownload, Firm, MarksoftMatter, PatentFile, User

logger = logging.getLogger(__name__)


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
    import app.tasks

    raw_parts: list[bytes] = []
    i = 0
    while True:
        key = _etebs_raw_key(firm_id, notif.evrak_no, i)
        if not app.tasks._storage.exists(key):
            break
        raw_parts.append(app.tasks._storage.get(key))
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
    import app.tasks

    if _ledger_entry(db, firm_id, notif.evrak_no) is not None:
        logger.debug("ETEBS: skipping %s — ledger row exists", notif.evrak_no)
        return "skipped"

    part0_key = _etebs_raw_key(firm_id, notif.evrak_no, 0)
    if app.tasks._storage.exists(part0_key):
        # Crash window from a previous run: bytes were persisted but the
        # ledger row was not. Reuse them; never re-download.
        return _persist_ledger_from_local_blobs(db, firm_id, notif)

    try:
        parts = asyncio.run(app.tasks._fetch_document(token, notif.evrak_no))
    except ETEBSError as exc:
        if exc.code != _ETEBS_ALREADY_DOWNLOADED:
            raise
        if app.tasks._storage.exists(part0_key):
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
        app.tasks._storage.save(_etebs_raw_key(firm_id, notif.evrak_no, i), pdf_bytes)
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


@procrastinate_app.task(name="app.tasks.fetch_and_persist_etebs", queue="ocr_high", retry=0)  # at-most-once (ADR-0012 rule 3)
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
    import app.tasks

    fid = uuid.UUID(firm_id)
    db = app.tasks._get_worker_session(fid)
    downloaded = reused = skipped = failed = 0
    try:
        # Read the firm's token column, falling back to env var.
        firm = db.get_one(Firm, fid)
        token = firm.etebs_token or app.tasks.settings.etebs_token
        if not token:
            logger.warning(
                "ETEBS pull requested but no token configured for firm %s", firm_id
            )
            return

        notifications = asyncio.run(app.tasks._fetch_notifications(token))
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
        app.tasks.record_audit(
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
            app.tasks.process_etebs_downloads.configure(
                queue="ocr_high",
                lock=f"etebs_process_{firm_id}",
            ).defer(firm_id=firm_id)
        except Exception:
            logger.exception(
                "Failed to defer process_etebs_downloads for firm %s", firm_id
            )


@procrastinate_app.task(
    name="app.tasks.process_etebs_downloads",
    queue="ocr_high", retry=2
)  # freely retryable: reads only local storage + DB
def process_etebs_downloads(firm_id: str) -> None:
    """Phase 2 (ADR-0012): for each ledger row with status='downloaded',
    read raw bytes from storage (NEVER calls DOWNLOAD_DOCUMENT), match
    dosya_no → matter, create Document rows, enqueue OCR, record audit,
    set status='processed'. Commits per ledger row."""
    import app.tasks

    fid = uuid.UUID(firm_id)
    db = app.tasks._get_worker_session(fid)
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
    import app.tasks

    metadata = row.source_metadata or {}
    part_count = int(metadata.get("part_count") or 1)
    part_descriptions = metadata.get("part_descriptions") or []
    dosya_turu = metadata.get("dosya_turu") or ""

    keys = [_etebs_raw_key(firm_id, row.evrak_no, i) for i in range(part_count)]
    if not all(app.tasks._storage.exists(k) for k in keys):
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
        app.tasks.process_document_ocr.configure(
            queue="ocr_high",
            lock="document_" + str(doc.id),
        ).defer(
            document_id=str(doc.id),
            firm_id=str(firm_id),
        )

        app.tasks.record_audit(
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
    import app.tasks

    app.tasks.record_audit(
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
