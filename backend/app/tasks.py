"""Procrastinate task definitions for OCR processing, AI draft generation,
ETEBS tebliğ ingestion, and outbound email.

Per ADR-0002: Postgres LISTEN/NOTIFY-backed queue, no Redis.
Per ADR-0004: every task touching a tenant-scoped table must take
firm_id explicitly and SET LOCAL app.firm_id itself — the worker
has no HTTP request/JWT to derive it from.
"""

import asyncio
import base64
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
from app.etebs import ETEBSClient, ETEBSTokenExpiredError, map_dosya_turu
from app.extraction import create_deadline_from_extraction, extract
from app.models import AIDraft, Document, Email, Firm, PatentFile, SmsMessage
from app.sms import _iletimerkezi_send, _record_sms_audit, _resolve_sms_credentials
from app.storage import LocalDiskStorage, make_storage_key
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

        deadline = create_deadline_from_extraction(file.id, parsed, file)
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


# --- ETEBS tebliğ ingestion (spec 019) ---


def _find_or_create_file(
    db: Session, firm_id: uuid.UUID, application_no: str, ip_type: str | None = None
) -> PatentFile:
    """Match a tebliğ's dosya_no to an existing patent_files row by
    application_no, or create a stub matter if none exists. When creating,
    ip_type is set from the ETEBS DOSYA_TURU mapping (ADR-0008). Existing
    matters are NOT updated — overwriting ip_type silently is worse than
    leaving it as the user set it."""
    existing = db.query(PatentFile).filter_by(application_no=application_no).first()
    if existing:
        return existing
    file = PatentFile(
        id=uuid.uuid4(),
        firm_id=firm_id,
        application_no=application_no,
        status="active",
        ip_type=ip_type,
    )
    db.add(file)
    db.flush()
    return file


def _is_duplicate_etebs(db: Session, firm_id: uuid.UUID, evrak_no: str) -> bool:
    """Check if a tebliğ with this evrak_no has already been ingested
    (stored in documents.extracted_data)."""
    from sqlalchemy import String, cast

    # extracted_data->>'evrak_no' is the fastest check; cast to text for
    # the comparison. This avoids a dedicated column (spec 019 non-goal:
    # no new tables or columns).
    return (
        db.query(Document.id)
        .filter(
            Document.firm_id == firm_id,
            Document.document_type == "tebligat",
            cast(Document.extracted_data["evrak_no"], String) == evrak_no,
        )
        .first()
        is not None
    )


@procrastinate_app.task(queue="ocr_high", retry=2)
def pull_etebs_notifications(firm_id: str) -> None:
    """Pull daily tebliğ from ETEBS → download each document →
    store as Document rows → enqueue OCR for each.

    The ETEBS token is firm-specific (spec 025). The task reads the
    firm's `etebs_token` column first, falling back to
    `settings.etebs_token` env var when the column is NULL (pilot
    compatibility, spec 025 resolved question 3).
    """
    db = _get_worker_session(uuid.UUID(firm_id))
    ingested = 0
    skipped = 0
    try:
        # Read the firm's token column, falling back to env var.
        firm = db.get_one(Firm, uuid.UUID(firm_id))
        token = firm.etebs_token or settings.etebs_token
        if not token:
            logger.warning("ETEBS pull requested but no token configured for firm %s", firm_id)
            return

        notifications = asyncio.run(_fetch_notifications(token))
        logger.info("ETEBS: %d notifications for firm %s", len(notifications), firm_id)

        for notif in notifications:
            if _is_duplicate_etebs(db, uuid.UUID(firm_id), notif.evrak_no):
                logger.debug("ETEBS: skipping duplicate %s", notif.evrak_no)
                skipped += 1
                continue

            # Download the document parts (üst yazı + ekler).
            parts = asyncio.run(_fetch_document(token, notif.evrak_no))
            if not parts:
                logger.warning("ETEBS: no parts for %s", notif.evrak_no)
                continue

            # Match or create the matter.
            file = _find_or_create_file(
                db, uuid.UUID(firm_id), notif.dosya_no, map_dosya_turu(notif.dosya_turu)
            )

            # Store the first part as the main document. Additional parts
            # are stored as separate documents linked to the same file.
            for i, part in enumerate(parts):
                pdf_bytes = base64.b64decode(part.base64_content)
                storage_key = make_storage_key(f"{notif.evrak_no}_{i}.pdf")
                _storage.save(storage_key, pdf_bytes)

                doc = Document(
                    id=uuid.uuid4(),
                    firm_id=uuid.UUID(firm_id),
                    file_id=file.id,
                    document_type="tebligat",
                    original_filename=f"{notif.evrak_no}_{i}.pdf",
                    storage_key=storage_key,
                    uploaded_by=None,
                    processed_status="pending",
                    extracted_data={
                        "evrak_no": notif.evrak_no,
                        "dosya_no": notif.dosya_no,
                        "dosya_turu": notif.dosya_turu,
                        "belge_aciklamasi": notif.belge_aciklamasi,
                        "ilgili_vekil": notif.ilgili_vekil,
                        "teblig_tarihi": notif.teblig_tarihi.isoformat(),
                        "uygulama_konma_tarihi": notif.uygulama_konma_tarihi.isoformat(),
                        "belge_tarihi": notif.belge_tarihi.isoformat(),
                        "tebellugeden": notif.tebellugeden,
                        "part_index": i,
                        "part_description": part.belge_aciklamasi,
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
                    firm_id=firm_id,
                )

                record_audit(
                    db,
                    firm_id=uuid.UUID(firm_id),
                    actor=None,
                    action="etebs.ingest",
                    target_type="document",
                    target_id=doc.id,
                    metadata={
                        "evrak_no": notif.evrak_no,
                        "dosya_no": notif.dosya_no,
                        "dosya_turu": notif.dosya_turu,
                        "file_id": str(file.id),
                        "part_index": i,
                    },
                )
                ingested += 1

        # Record the pull summary as an audit event for the status endpoint.
        record_audit(
            db,
            firm_id=uuid.UUID(firm_id),
            actor=None,
            action="etebs.pull",
            target_type="firm",
            target_id=uuid.UUID(firm_id),
            metadata={
                "ingested": ingested,
                "skipped": skipped,
            },
        )

        db.commit()
        logger.info(
            "ETEBS pull complete: %d ingested, %d skipped (duplicates)",
            ingested,
            skipped,
        )
    except ETEBSTokenExpiredError:
        db.rollback()
        logger.error("ETEBS token expired or invalid — admin must obtain a new token")
        raise
    except Exception:
        db.rollback()
        logger.exception("ETEBS pull failed")
        raise
    finally:
        db.close()


async def _fetch_notifications(token: str) -> list:
    """Fetch daily notifications from ETEBS."""

    async with ETEBSClient(
        token, base_url=settings.etebs_base_url
    ) as client:
        return await client.get_daily_notifications()


async def _fetch_document(token: str, evrak_no: str) -> list:
    """Download a specific tebliğ document from ETEBS."""
    async with ETEBSClient(
        token, base_url=settings.etebs_base_url
    ) as client:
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
            logger.warning("Email %s is not queued (status=%s) — skipping", email_id, email.status)
            return

        message_id, error = asyncio.run(_smtp_send(email, db))

        if error is None and message_id is None:
            # smtp_host not configured — skip, not fail.
            email.status = "skipped"
            _record_email_audit(db, firm_id=uuid.UUID(firm_id), email=email, action="email.skip")
        elif error is None:
            email.status = "sent"
            email.smtp_message_id = message_id
            email.sent_at = datetime.now(UTC)
            _record_email_audit(db, firm_id=uuid.UUID(firm_id), email=email, action="email.send")
        else:
            # Check if it's a permanent (5xx) or transient (4xx) failure.
            # aiosmtplib.SMTPResponseException was caught in _smtp_send and
            # stringified as "SMTP {code}: {message}". Parse the code.
            is_permanent = error.startswith("SMTP 5")
            email.smtp_error = error
            if is_permanent:
                email.status = "failed"
                _record_email_audit(db, firm_id=uuid.UUID(firm_id), email=email, action="email.fail")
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
            logger.warning("SMS %s is not queued (status=%s) — skipping", sms_id, sms.status)
            return

        creds = _resolve_sms_credentials(db, uuid.UUID(firm_id))
        if creds is None:
            sms.status = "skipped"
            _record_sms_audit(db, firm_id=uuid.UUID(firm_id), sms=sms, action="sms.skip")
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
            _record_sms_audit(db, firm_id=uuid.UUID(firm_id), sms=sms, action="sms.send")
        else:
            sms.provider_error = error
            sms.status = "failed"
            _record_sms_audit(db, firm_id=uuid.UUID(firm_id), sms=sms, action="sms.fail")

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
    reminder_days = get_reminder_days()
    sms_levels = get_sms_reminder_levels()
    today = datetime.now(UTC).date()

    for fid in firm_ids:
        db = _get_worker_session(fid)
        try:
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
                template_key = "deadline_overdue" if candidate.is_overdue else "deadline_reminder"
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
                    candidate.is_overdue
                    or candidate.reminder_level in sms_levels
                ) and phones and not _sms_already_sent(
                    db, candidate.deadline.id, candidate.reminder_level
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
