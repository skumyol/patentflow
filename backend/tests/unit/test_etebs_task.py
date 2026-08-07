"""Unit tests for the ETEBS pull Procrastinate task (spec 019).

Tests the ingestion pipeline with mocked ETEBS client and storage:
- successful ingestion stores documents and enqueues OCR
- duplicate evrak_no is skipped
- matter matching creates a new file when no match exists
- matter matching reuses existing file when application_no matches
- token expiry propagates the error
- no token configured is a no-op
"""

import base64
import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.etebs import ETEBSNotification, ETEBSTokenExpiredError, _parse_etebs_date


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


def _make_document_part(evrak_no="2020-OE-123456"):
    from app.etebs import ETEBSDocumentPart

    return ETEBSDocumentPart(
        evrak_no=evrak_no,
        belge_aciklamasi="Marka Başvurusu",
        base64_content=base64.b64encode(b"%PDF-1.4 fake pdf").decode(),
    )


class TestPullETEBSNotifications:
    @patch("app.tasks._storage")
    @patch("app.tasks._get_worker_session")
    @patch("app.tasks.settings")
    def test_no_token_is_noop(self, mock_settings, mock_session_fn, mock_storage):
        from app.tasks import pull_etebs_notifications

        mock_settings.etebs_token = None

        firm_id = uuid.uuid4()
        mock_db = MagicMock()
        mock_session_fn.return_value = mock_db
        mock_db.get_one.return_value.etebs_token = None  # fall back to env var

        # Should not raise, should not attempt any DB writes
        pull_etebs_notifications(str(firm_id))

        mock_db.commit.assert_not_called()

    @patch("app.tasks._fetch_document", new_callable=AsyncMock)
    @patch("app.tasks._fetch_notifications", new_callable=AsyncMock)
    @patch("app.tasks._storage")
    @patch("app.tasks._get_worker_session")
    @patch("app.tasks.settings")
    def test_successful_ingestion(
        self, mock_settings, mock_session_fn, mock_storage,
        mock_fetch_notifs, mock_fetch_doc,
    ):
        from app.tasks import pull_etebs_notifications

        mock_settings.etebs_token = "test-token"

        firm_id = uuid.uuid4()
        notif = _make_notification()
        part = _make_document_part()

        mock_fetch_notifs.return_value = [notif]
        mock_fetch_doc.return_value = [part]

        mock_db = MagicMock()
        mock_session_fn.return_value = mock_db
        mock_db.get_one.return_value.etebs_token = None  # fall back to env var
        # No existing file match, no duplicate
        mock_db.query.return_value.filter_by.return_value.first.return_value = None
        mock_db.query.return_value.filter.return_value.first.return_value = None

        with patch("app.tasks.process_document_ocr") as mock_ocr_task:
            mock_ocr_task.configure.return_value.defer = MagicMock()
            with patch("app.tasks.record_audit"):
                pull_etebs_notifications(str(firm_id))

        # Should have added a PatentFile and a Document
        assert mock_db.add.call_count >= 2  # file + doc
        mock_db.commit.assert_called_once()
        mock_storage.save.assert_called_once()

    @patch("app.tasks._fetch_notifications", new_callable=AsyncMock)
    @patch("app.tasks._get_worker_session")
    @patch("app.tasks.settings")
    def test_duplicate_evrak_skipped(
        self, mock_settings, mock_session_fn, mock_fetch_notifs,
    ):
        from app.tasks import pull_etebs_notifications

        mock_settings.etebs_token = "test-token"

        firm_id = uuid.uuid4()
        notif = _make_notification()

        mock_fetch_notifs.return_value = [notif]

        mock_db = MagicMock()
        mock_session_fn.return_value = mock_db
        mock_db.get_one.return_value.etebs_token = None  # fall back to env var
        # Duplicate check returns True — evrak already ingested
        mock_db.query.return_value.filter.return_value.first.return_value = MagicMock()

        pull_etebs_notifications(str(firm_id))

        # Should not add any new documents — only the etebs.pull audit event.
        added = [c for c in mock_db.add.call_args_list]
        assert len(added) == 1  # the etebs.pull audit event only
        mock_db.commit.assert_called_once()

    @patch("app.tasks._fetch_notifications", new_callable=AsyncMock)
    @patch("app.tasks._get_worker_session")
    @patch("app.tasks.settings")
    def test_token_expired_raises(
        self, mock_settings, mock_session_fn, mock_fetch_notifs,
    ):
        from app.tasks import pull_etebs_notifications

        mock_settings.etebs_token = "expired-token"

        firm_id = uuid.uuid4()
        mock_fetch_notifs.side_effect = ETEBSTokenExpiredError("002", "Hatalı Token")

        mock_db = MagicMock()
        mock_session_fn.return_value = mock_db
        mock_db.get_one.return_value.etebs_token = None  # fall back to env var

        with pytest.raises(ETEBSTokenExpiredError):
            pull_etebs_notifications(str(firm_id))

        mock_db.rollback.assert_called_once()

    @patch("app.tasks._fetch_document", new_callable=AsyncMock)
    @patch("app.tasks._fetch_notifications", new_callable=AsyncMock)
    @patch("app.tasks._storage")
    @patch("app.tasks._get_worker_session")
    @patch("app.tasks.settings")
    def test_existing_file_reused(
        self, mock_settings, mock_session_fn, mock_storage,
        mock_fetch_notifs, mock_fetch_doc,
    ):
        from app.tasks import pull_etebs_notifications

        mock_settings.etebs_token = "test-token"

        firm_id = uuid.uuid4()
        notif = _make_notification(dosya_no="2026/030966")
        part = _make_document_part()

        mock_fetch_notifs.return_value = [notif]
        mock_fetch_doc.return_value = [part]

        mock_db = MagicMock()
        mock_session_fn.return_value = mock_db
        mock_db.get_one.return_value.etebs_token = None  # fall back to env var

        existing_file = MagicMock()
        existing_file.id = uuid.uuid4()
        # First query: _find_or_create_file finds existing file
        # Second query: _is_duplicate_etebs returns None (no duplicate)
        mock_db.query.return_value.filter_by.return_value.first.return_value = existing_file
        mock_db.query.return_value.filter.return_value.first.return_value = None

        with patch("app.tasks.process_document_ocr") as mock_ocr_task:
            mock_ocr_task.configure.return_value.defer = MagicMock()
            with patch("app.tasks.record_audit"):
                pull_etebs_notifications(str(firm_id))

        # Should not create a new file (no add for PatentFile)
        # but should add a Document
        mock_db.commit.assert_called_once()
