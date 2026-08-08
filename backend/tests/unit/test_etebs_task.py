"""Unit tests for the two-phase ETEBS ingest tasks (spec 019 / ADR-0012).

Phase 1 (`fetch_and_persist_etebs`, retry=0) downloads each new evrak at
most once, persists the raw PDF bytes to storage and a ledger row to the
DB, and commits per evrak. Phase 2 (`process_etebs_downloads`, retry=2)
reads raw bytes from storage — it NEVER calls DOWNLOAD_DOCUMENT — and
creates Document rows + OCR jobs.

The tests use a small stateful fake DB (pending adds are only visible
after commit, and rollback drops them) because the whole point of
ADR-0012 is crash behaviour: the loss-window test simulates a crash
between a successful download and the ledger commit, then asserts the
re-run does NOT call DOWNLOAD_DOCUMENT again.
"""

import base64
import contextlib
import hashlib
import uuid
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.etebs import (
    ETEBSError,
    ETEBSNotification,
    ETEBSTokenExpiredError,
    _parse_etebs_date,
)
from app.models import (
    Document,
    Email,
    EtebsDownload,
    Firm,
    MarksoftMatter,
    PatentFile,
    User,
)

RAW_PDF = b"%PDF-1.4 fake pdf"


def _make_notification(evrak_no="2020-OE-123456", dosya_no="2020/1234"):
    return ETEBSNotification(
        evrak_no=evrak_no,
        dosya_no=dosya_no,
        dosya_turu="MARKA",
        uygulama_konma_tarihi=_parse_etebs_date("2020-07-16T17:33:47.000Z"),
        belge_tarihi=_parse_etebs_date("2020-07-16T08:06:47.000Z"),
        belge_aciklamasi="Marka Başvurusu",
        ilgili_vekil="MURAT DAYANAN",
        teblig_tarihi=_parse_etebs_date("2020-07-17T09:00:23.000Z"),
        tebellugeden="MURAT DAYANAN",
    )


def _make_part(
    evrak_no="2020-OE-123456", content=RAW_PDF, description="Marka Başvurusu"
):
    from app.etebs import ETEBSDocumentPart

    return ETEBSDocumentPart(
        evrak_no=evrak_no,
        belge_aciklamasi=description,
        base64_content=base64.b64encode(content).decode(),
    )


class _FakeStorage:
    """Dict-backed stand-in for LocalDiskStorage."""

    def __init__(self):
        self.blobs: dict[str, bytes] = {}

    def save(self, key, data):
        self.blobs[key] = data

    def get(self, key):
        if key not in self.blobs:
            raise FileNotFoundError(key)
        return self.blobs[key]

    def exists(self, key):
        return key in self.blobs


class _FakeQuery:
    def __init__(self, db, entity):
        self._db = db
        self._entity = entity
        self._filters = {}

    def filter_by(self, **kwargs):
        self._filters.update(kwargs)
        return self

    def order_by(self, *args):
        return self

    def first(self):
        rows = self._match()
        return rows[0] if rows else None

    def all(self):
        return list(self._match())

    def _rows(self):
        # The ETEBS tasks query: EtebsDownload (ledger),
        # PatentFile (matter match), Document.id (idempotency check),
        # MarksoftMatter (ADR-0010 matter cache).
        if self._entity is EtebsDownload:
            stored = self._db.ledger
            pending_type = EtebsDownload
        elif self._entity is PatentFile:
            stored = self._db.files
            pending_type = PatentFile
        elif self._entity is MarksoftMatter:
            stored = self._db.marksoft_matters
            pending_type = MarksoftMatter
        elif self._entity is Email:
            stored = self._db.emails
            pending_type = Email
        else:  # Document.id instrumented attribute
            stored = self._db.documents
            pending_type = Document
        return stored + [o for o in self._db._pending if isinstance(o, pending_type)]

    def _match(self):
        return [
            r
            for r in self._rows()
            if all(getattr(r, k) == v for k, v in self._filters.items())
        ]


class _FakeDb:
    """Transaction-aware fake Session: adds stay pending until commit,
    rollback drops them. `crash_on_commit` makes the next commit raise —
    the ADR-0012 loss-window simulation."""

    def __init__(self, firm):
        self.firm = firm
        self.ledger: list[EtebsDownload] = []
        self.files: list[PatentFile] = []
        self.documents: list[Document] = []
        self.marksoft_matters: list[MarksoftMatter] = []
        self.emails: list[Email] = []
        self.client_user: User | None = None
        self._pending: list = []
        self.commits = 0
        self.rollbacks = 0
        self.crash_on_commit = False

    def get_one(self, model, pk):
        if model is Firm:
            return self.firm
        if model is User:
            return self.client_user
        raise AssertionError(f"Unexpected get_one for {model}")

    def query(self, entity):
        return _FakeQuery(self, entity)

    def add(self, obj):
        self._pending.append(obj)

    def flush(self):
        pass

    def commit(self):
        if self.crash_on_commit:
            self.crash_on_commit = False
            self._pending.clear()
            raise RuntimeError("simulated crash")
        for obj in self._pending:
            if isinstance(obj, EtebsDownload):
                self.ledger.append(obj)
            elif isinstance(obj, PatentFile):
                self.files.append(obj)
            elif isinstance(obj, Document):
                self.documents.append(obj)
            elif isinstance(obj, MarksoftMatter):
                self.marksoft_matters.append(obj)
            elif isinstance(obj, Email):
                self.emails.append(obj)
        self._pending.clear()
        self.commits += 1

    def rollback(self):
        self._pending.clear()
        self.rollbacks += 1

    def close(self):
        pass

    def execute(self, stmt, params=None):
        # Deduplication check for client tebliğ email: returns an object
        # whose .first() returns None (no existing email) so the email
        # is always generated on first pass.
        result = MagicMock()
        result.first.return_value = None
        return result


def _make_firm(token=None):
    firm = Firm(name="Test Firm")
    firm.id = uuid.uuid4()
    firm.etebs_token = token
    return firm


@contextlib.contextmanager
def _task_env(db, storage, *, token="env-token"):
    with (
        patch("app.tasks._get_worker_session", return_value=db),
        patch("app.tasks._storage", storage),
        patch("app.tasks.settings") as mock_settings,
        patch("app.tasks._fetch_notifications", new_callable=AsyncMock) as m_notifs,
        patch("app.tasks._fetch_document", new_callable=AsyncMock) as m_download,
        patch("app.tasks.process_document_ocr") as m_ocr,
        patch("app.tasks.process_etebs_downloads") as m_process,
        patch("app.tasks.record_audit") as m_audit,
        patch("app.tasks.send_email_task") as m_email_task,
    ):
        mock_settings.etebs_token = token
        m_ocr.configure.return_value.defer = MagicMock()
        m_email_task.defer = MagicMock()
        yield SimpleNamespace(
            settings=mock_settings,
            notifications=m_notifs,
            download=m_download,
            ocr=m_ocr,
            process=m_process,
            audit=m_audit,
            email_task=m_email_task,
        )


# --- Phase 1: fetch_and_persist_etebs ---


class TestFetchAndPersist:
    def test_no_token_is_noop(self):
        from app.tasks import fetch_and_persist_etebs

        db = _FakeDb(_make_firm(token=None))
        storage = _FakeStorage()
        with _task_env(db, storage, token=None) as env:
            fetch_and_persist_etebs(str(db.firm.id))

        env.notifications.assert_not_called()
        env.download.assert_not_called()
        assert db.ledger == []
        assert db.commits == 0

    def test_download_persists_raw_bytes_and_ledger_row(self):
        from app.tasks import fetch_and_persist_etebs

        notif = _make_notification()
        part = _make_part()
        db = _FakeDb(_make_firm())
        storage = _FakeStorage()
        with _task_env(db, storage) as env:
            env.notifications.return_value = [notif]
            env.download.return_value = [part]
            fetch_and_persist_etebs(str(db.firm.id))

        # Raw bytes persisted at the deterministic key.
        key = f"etebs/{db.firm.id}/{notif.evrak_no}.pdf"
        assert storage.blobs[key] == RAW_PDF

        # Ledger row written with hash + notification metadata.
        assert len(db.ledger) == 1
        row = db.ledger[0]
        assert row.status == "downloaded"
        assert row.evrak_no == notif.evrak_no
        assert row.dosya_no == notif.dosya_no
        assert row.raw_storage_key == key
        assert row.raw_response_hash == hashlib.sha256(RAW_PDF).hexdigest()
        assert row.downloaded_at is not None
        assert row.source_metadata["part_count"] == 1
        assert row.source_metadata["dosya_turu"] == "MARKA"

        # DOWNLOAD_DOCUMENT called exactly once for this evrak.
        env.download.assert_called_once_with("env-token", notif.evrak_no)

        # One commit for the evrak, one for the summary audit event.
        assert db.commits == 2

        # Phase 2 deferred for the firm.
        env.process.configure.assert_called_once()
        env.process.configure.return_value.defer.assert_called_once_with(
            firm_id=str(db.firm.id)
        )

        # Pull summary audit event for GET /etebs/status.
        pull_audits = [
            c for c in env.audit.call_args_list if c.kwargs["action"] == "etebs.pull"
        ]
        assert len(pull_audits) == 1
        assert pull_audits[0].kwargs["metadata"]["ingested"] == 1

    def test_commit_per_evrak(self):
        from app.tasks import fetch_and_persist_etebs

        notifs = [_make_notification(evrak_no=f"EVR-{i}") for i in range(3)]
        db = _FakeDb(_make_firm())
        storage = _FakeStorage()
        with _task_env(db, storage) as env:
            env.notifications.return_value = notifs
            env.download.side_effect = lambda token, evrak: [_make_part(evrak_no=evrak)]
            fetch_and_persist_etebs(str(db.firm.id))

        assert len(db.ledger) == 3
        # 3 per-evrak commits + 1 summary commit.
        assert db.commits == 4

    def test_existing_ledger_row_skips_download(self):
        from app.tasks import fetch_and_persist_etebs

        notif = _make_notification()
        db = _FakeDb(_make_firm())
        db.ledger.append(
            EtebsDownload(
                id=uuid.uuid4(),
                firm_id=db.firm.id,
                evrak_no=notif.evrak_no,
                dosya_no=notif.dosya_no,
                status="processed",
            )
        )
        storage = _FakeStorage()
        with _task_env(db, storage) as env:
            env.notifications.return_value = [notif]
            fetch_and_persist_etebs(str(db.firm.id))

        env.download.assert_not_called()
        assert storage.blobs == {}
        assert len(db.ledger) == 1  # no new row

    def test_existing_blob_without_ledger_is_reused(self):
        """Crash window: a previous run persisted the bytes but not the
        ledger row. The re-run must reuse the blob, not re-download."""
        from app.tasks import fetch_and_persist_etebs

        notif = _make_notification()
        db = _FakeDb(_make_firm())
        storage = _FakeStorage()
        key = f"etebs/{db.firm.id}/{notif.evrak_no}.pdf"
        storage.blobs[key] = RAW_PDF
        with _task_env(db, storage) as env:
            env.notifications.return_value = [notif]
            fetch_and_persist_etebs(str(db.firm.id))

        env.download.assert_not_called()
        assert len(db.ledger) == 1
        row = db.ledger[0]
        assert row.status == "downloaded"
        assert row.raw_storage_key == key
        assert row.raw_response_hash == hashlib.sha256(RAW_PDF).hexdigest()

    def test_005_with_local_blob_reuses_blob(self):
        """005 (already downloaded) + local blob = 'already have it',
        not an error (ADR-0012 rule 5)."""
        from app.tasks import fetch_and_persist_etebs

        notif = _make_notification()
        db = _FakeDb(_make_firm())
        storage = _FakeStorage()
        fid = db.firm.id

        async def download_then_005(token, evrak_no):
            # Another worker persisted the blob between our exists-check
            # and the download call.
            storage.blobs[f"etebs/{fid}/{evrak_no}.pdf"] = RAW_PDF
            raise ETEBSError("005", "Daha Önce İndirilmiş Evrak")

        with _task_env(db, storage) as env:
            env.notifications.return_value = [notif]
            env.download.side_effect = download_then_005
            fetch_and_persist_etebs(str(fid))

        assert len(db.ledger) == 1
        assert db.ledger[0].status == "downloaded"
        assert db.ledger[0].raw_response_hash == hashlib.sha256(RAW_PDF).hexdigest()

    def test_005_without_blob_marks_failed(self):
        """005 with no local copy is a true loss event: ledger failed,
        logged for manual recovery (ADR-0012 rule 5)."""
        from app.tasks import fetch_and_persist_etebs

        notif = _make_notification()
        db = _FakeDb(_make_firm())
        storage = _FakeStorage()
        with _task_env(db, storage) as env:
            env.notifications.return_value = [notif]
            env.download.side_effect = ETEBSError("005", "Daha Önce İndirilmiş Evrak")
            fetch_and_persist_etebs(str(db.firm.id))  # must not raise

        assert len(db.ledger) == 1
        row = db.ledger[0]
        assert row.status == "failed"
        assert row.raw_storage_key is None
        assert row.raw_response_hash is None
        # Phase 2 is still deferred (other rows may be processable).
        env.process.configure.return_value.defer.assert_called_once()

    def test_other_etebs_error_aborts_pull(self):
        from app.tasks import fetch_and_persist_etebs

        db = _FakeDb(_make_firm())
        storage = _FakeStorage()
        with _task_env(db, storage) as env:
            env.notifications.return_value = [_make_notification()]
            env.download.side_effect = ETEBSError("003", "Sistem Hatası")
            with pytest.raises(ETEBSError):
                fetch_and_persist_etebs(str(db.firm.id))

        assert db.rollbacks == 1

    def test_token_expired_raises(self):
        from app.tasks import fetch_and_persist_etebs

        db = _FakeDb(_make_firm())
        storage = _FakeStorage()
        with _task_env(db, storage) as env:
            env.notifications.side_effect = ETEBSTokenExpiredError(
                "002", "Hatalı Token"
            )
            with pytest.raises(ETEBSTokenExpiredError):
                fetch_and_persist_etebs(str(db.firm.id))

        assert db.rollbacks == 1

    def test_multi_part_evrak_persists_each_part(self):
        from app.tasks import fetch_and_persist_etebs

        notif = _make_notification()
        parts = [
            _make_part(content=b"part-0", description="Üst yazı"),
            _make_part(content=b"part-1", description="Ek 1"),
        ]
        db = _FakeDb(_make_firm())
        storage = _FakeStorage()
        with _task_env(db, storage) as env:
            env.notifications.return_value = [notif]
            env.download.return_value = parts
            fetch_and_persist_etebs(str(db.firm.id))

        fid = db.firm.id
        assert storage.blobs[f"etebs/{fid}/{notif.evrak_no}.pdf"] == b"part-0"
        assert storage.blobs[f"etebs/{fid}/{notif.evrak_no}.1.pdf"] == b"part-1"
        row = db.ledger[0]
        assert row.source_metadata["part_count"] == 2
        assert row.source_metadata["part_descriptions"] == ["Üst yazı", "Ek 1"]
        assert row.raw_response_hash == hashlib.sha256(b"part-0part-1").hexdigest()


# --- Phase 2: process_etebs_downloads ---


def _seed_ledger_row(
    db, storage, *, part_count=1, status="downloaded", descriptions=None
):
    """Persist a ledger row + its raw blobs, as Phase 1 would have."""
    notif = _make_notification()
    fid = db.firm.id
    metadata = {
        "evrak_no": notif.evrak_no,
        "dosya_no": notif.dosya_no,
        "dosya_turu": notif.dosya_turu,
        "belge_aciklamasi": notif.belge_aciklamasi,
        "ilgili_vekil": notif.ilgili_vekil,
        "teblig_tarihi": notif.teblig_tarihi.isoformat(),
        "uygulama_konma_tarihi": notif.uygulama_konma_tarihi.isoformat(),
        "belge_tarihi": notif.belge_tarihi.isoformat(),
        "tebellugeden": notif.tebellugeden,
        "part_count": part_count,
        "part_descriptions": descriptions or [],
    }
    row = EtebsDownload(
        id=uuid.uuid4(),
        firm_id=fid,
        evrak_no=notif.evrak_no,
        dosya_no=notif.dosya_no,
        raw_storage_key=f"etebs/{fid}/{notif.evrak_no}.pdf",
        raw_response_hash="x" * 64,
        downloaded_at=datetime.now(UTC),
        status=status,
        source_metadata=metadata,
    )
    db.ledger.append(row)
    for i in range(part_count):
        key = (
            f"etebs/{fid}/{notif.evrak_no}.pdf"
            if i == 0
            else f"etebs/{fid}/{notif.evrak_no}.{i}.pdf"
        )
        storage.blobs[key] = f"part-{i}".encode()
    return row


class TestProcessDownloads:
    def test_creates_documents_marks_processed_enqueues_ocr(self):
        from app.tasks import process_etebs_downloads

        db = _FakeDb(_make_firm())
        storage = _FakeStorage()
        row = _seed_ledger_row(db, storage)
        with _task_env(db, storage) as env:
            process_etebs_downloads(str(db.firm.id))

        # Phase 2 must never call DOWNLOAD_DOCUMENT.
        env.download.assert_not_called()
        env.notifications.assert_not_called()

        # Stub matter created from dosya_no.
        assert len(db.files) == 1
        file = db.files[0]
        assert file.application_no == "2020/1234"
        assert file.status == "active"
        assert file.ip_type == "trademark"  # MARKA mapped (ADR-0008)

        # Document created with the raw blob's key — no copy.
        assert len(db.documents) == 1
        doc = db.documents[0]
        assert doc.document_type == "tebligat"
        assert doc.storage_key == row.raw_storage_key
        assert doc.original_filename == f"{row.evrak_no}.pdf"
        assert doc.processed_status == "pending"
        assert doc.uploaded_by is None
        assert doc.file_id == file.id
        assert doc.extracted_data["evrak_no"] == row.evrak_no
        assert doc.extracted_data["source"] == "etebs"
        assert doc.extracted_data["part_index"] == 0

        # OCR enqueued, audit recorded, ledger marked processed.
        env.ocr.configure.return_value.defer.assert_called_once_with(
            document_id=str(doc.id), firm_id=str(db.firm.id)
        )
        ingest_audits = [
            c for c in env.audit.call_args_list if c.kwargs["action"] == "etebs.ingest"
        ]
        assert len(ingest_audits) == 1
        assert row.status == "processed"
        assert db.commits == 1

    def test_matches_existing_matter(self):
        from app.tasks import process_etebs_downloads

        db = _FakeDb(_make_firm())
        existing = PatentFile(
            id=uuid.uuid4(),
            firm_id=db.firm.id,
            application_no="2020/1234",
            status="active",
        )
        db.files.append(existing)
        storage = _FakeStorage()
        _seed_ledger_row(db, storage)
        with _task_env(db, storage):
            process_etebs_downloads(str(db.firm.id))

        assert len(db.files) == 1  # no new matter
        assert db.documents[0].file_id == existing.id

    def test_idempotent_when_document_already_exists(self):
        """A retry after a crash mid-row must not duplicate Documents,
        and still marks the ledger processed."""
        from app.tasks import process_etebs_downloads

        db = _FakeDb(_make_firm())
        storage = _FakeStorage()
        row = _seed_ledger_row(db, storage)
        db.documents.append(
            Document(
                id=uuid.uuid4(),
                firm_id=db.firm.id,
                file_id=uuid.uuid4(),
                document_type="tebligat",
                storage_key=row.raw_storage_key,
            )
        )
        with _task_env(db, storage) as env:
            process_etebs_downloads(str(db.firm.id))

        assert len(db.documents) == 1  # unchanged
        env.ocr.configure.assert_not_called()
        assert row.status == "processed"

    def test_missing_blob_marks_failed(self):
        from app.tasks import process_etebs_downloads

        db = _FakeDb(_make_firm())
        storage = _FakeStorage()
        row = _seed_ledger_row(db, storage)
        storage.blobs.clear()  # blob lost
        with _task_env(db, storage):
            process_etebs_downloads(str(db.firm.id))  # must not raise

        assert row.status == "failed"
        assert db.documents == []
        assert db.commits == 1

    def test_processed_rows_are_not_reprocessed(self):
        from app.tasks import process_etebs_downloads

        db = _FakeDb(_make_firm())
        storage = _FakeStorage()
        _seed_ledger_row(db, storage, status="processed")
        with _task_env(db, storage) as env:
            process_etebs_downloads(str(db.firm.id))

        assert db.documents == []
        env.ocr.configure.assert_not_called()
        assert db.commits == 0

    def test_multi_part_creates_one_document_per_part(self):
        from app.tasks import process_etebs_downloads

        db = _FakeDb(_make_firm())
        storage = _FakeStorage()
        _seed_ledger_row(db, storage, part_count=2, descriptions=["Üst yazı", "Ek 1"])
        with _task_env(db, storage):
            process_etebs_downloads(str(db.firm.id))

        assert len(db.documents) == 2
        keys = {d.storage_key for d in db.documents}
        fid = db.firm.id
        assert keys == {
            f"etebs/{fid}/2020-OE-123456.pdf",
            f"etebs/{fid}/2020-OE-123456.1.pdf",
        }
        assert db.documents[1].extracted_data["part_description"] == "Ek 1"
        assert db.documents[1].original_filename == "2020-OE-123456_1.pdf"

    def test_marksoft_cache_populates_matter_metadata(self):
        """When a Marksoft matter cache row matches the dosya_no, the
        created PatentFile is populated with Marksoft metadata (title,
        applicant, ip_type) instead of being an empty stub (ADR-0010)."""
        from app.tasks import process_etebs_downloads

        db = _FakeDb(_make_firm())
        storage = _FakeStorage()
        _seed_ledger_row(db, storage)
        fid = db.firm.id
        db.marksoft_matters.append(
            MarksoftMatter(
                id=uuid.uuid4(),
                firm_id=fid,
                application_no="2020/1234",
                title="ACME Mark",
                applicant="ACME Corp",
                ip_type="trademark",
                status="active",
            )
        )
        with _task_env(db, storage):
            process_etebs_downloads(str(db.firm.id))

        assert len(db.files) == 1
        file = db.files[0]
        assert file.application_no == "2020/1234"
        assert file.title == "ACME Mark"
        assert file.applicant == "ACME Corp"
        assert file.ip_type == "trademark"

    def test_client_email_generated_when_matter_has_client(self):
        """When the matter has a client_user_id, a queued draft email is
        created notifying the client of the tebliğ (spec 027)."""
        from app.tasks import process_etebs_downloads

        db = _FakeDb(_make_firm())
        client = User(
            id=uuid.uuid4(),
            firm_id=db.firm.id,
            email="client@test.com",
            password_hash="x",
        )
        db.client_user = client
        storage = _FakeStorage()
        _seed_ledger_row(db, storage)
        # Pre-seed a PatentFile with client_user_id so _find_or_create_file
        # finds it (instead of creating a new one without client_user_id).
        db.files.append(
            PatentFile(
                id=uuid.uuid4(),
                firm_id=db.firm.id,
                application_no="2020/1234",
                status="active",
                client_user_id=client.id,
            )
        )
        with _task_env(db, storage) as env:
            process_etebs_downloads(str(db.firm.id))

        assert len(db.emails) == 1
        email = db.emails[0]
        assert email.to_address == "client@test.com"
        assert email.template_key == "tebligat_client_notify"
        assert email.status == "queued"
        assert email.metadata_["evrak_no"] == "2020-OE-123456"
        env.email_task.defer.assert_called_once()

    def test_no_client_email_when_matter_has_no_client(self):
        """When the matter has no client_user_id, no email is generated."""
        from app.tasks import process_etebs_downloads

        db = _FakeDb(_make_firm())
        storage = _FakeStorage()
        _seed_ledger_row(db, storage)
        with _task_env(db, storage) as env:
            process_etebs_downloads(str(db.firm.id))

        assert db.emails == []
        env.email_task.defer.assert_not_called()


# --- The ADR-0012 loss-window test ---


class TestLossWindow:
    def test_crash_between_download_and_process_never_redownloads(self):
        """Simulate a crash after DOWNLOAD_DOCUMENT succeeds but before
        the ledger commit. Re-running the pull must NOT call
        DOWNLOAD_DOCUMENT again (TÜRKPATENT would answer 005 and the
        document would be lost) — the raw blob is reused, and Phase 2
        creates the Document from storage."""
        from app.tasks import fetch_and_persist_etebs, process_etebs_downloads

        notif = _make_notification()
        part = _make_part()
        db = _FakeDb(_make_firm())
        storage = _FakeStorage()

        with _task_env(db, storage) as env:
            env.notifications.return_value = [notif]
            env.download.return_value = [part]

            # Crash on the per-evrak ledger commit: bytes are in storage,
            # the ledger row is not.
            db.crash_on_commit = True
            with pytest.raises(RuntimeError, match="simulated crash"):
                fetch_and_persist_etebs(str(db.firm.id))
            assert db.ledger == []
            assert env.download.call_count == 1

            # Re-run the pull: the blob guard must make this a reuse, not
            # a second DOWNLOAD_DOCUMENT call.
            fetch_and_persist_etebs(str(db.firm.id))
            assert env.download.call_count == 1  # NOT called again
            assert len(db.ledger) == 1
            assert db.ledger[0].status == "downloaded"

            # Phase 2 creates the Document from the persisted bytes.
            process_etebs_downloads(str(db.firm.id))
            assert env.download.call_count == 1  # Phase 2 never downloads
            assert len(db.documents) == 1
            doc = db.documents[0]
            assert storage.get(doc.storage_key) == RAW_PDF
            assert db.ledger[0].status == "processed"
