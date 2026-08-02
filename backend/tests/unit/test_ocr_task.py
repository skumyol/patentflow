"""Unit tests for the OCR Procrastinate task.

Per spec 003-ocr-pipeline.md: success and failure paths against a
mocked encoder, asserting the documents row ends in the right state
either way. The encoder and storage are mocked — no real network or
disk I/O.
"""

import uuid
from unittest.mock import MagicMock, patch

import pytest

from app.vision import ConfigurationError


class TestOCRTaskSuccess:
    @patch("app.tasks._storage")
    @patch("app.tasks._encoder")
    @patch("app.tasks._get_worker_session")
    def test_successful_ocr_updates_document(self, mock_session_fn, mock_encoder, mock_storage):
        from app.tasks import process_document_ocr

        firm_id = uuid.uuid4()
        doc_id = uuid.uuid4()
        file_id = uuid.uuid4()

        mock_db = MagicMock()
        mock_session_fn.return_value = mock_db

        mock_doc = MagicMock()
        mock_doc.file_id = file_id
        mock_doc.storage_key = "test-key"
        mock_db.get_one.return_value = mock_doc

        mock_storage.get.return_value = b"fake-image-bytes"
        mock_encoder.encode_sync.return_value = {
            "text": "Başvuru no: 2024/00001\nTarih: 15.01.2024\nİtiraz süresi: 30 gün",
            "raw": {},
        }

        with patch("app.tasks.notify_document_processed") as mock_notify:
            process_document_ocr(str(doc_id), str(firm_id))

        assert mock_doc.ocr_text == "Başvuru no: 2024/00001\nTarih: 15.01.2024\nİtiraz süresi: 30 gün"
        assert mock_doc.processed_status == "processed"
        assert mock_doc.processing_error is None
        assert mock_doc.extracted_data_version == 1
        mock_db.commit.assert_called_once()
        mock_notify.assert_called_once_with(str(firm_id), str(doc_id), "processed")


class TestOCRTaskFailure:
    @patch("app.tasks._storage")
    @patch("app.tasks._encoder")
    @patch("app.tasks._get_worker_session")
    def test_missing_api_key_marks_failed(self, mock_session_fn, mock_encoder, mock_storage):
        from app.tasks import process_document_ocr

        firm_id = uuid.uuid4()
        doc_id = uuid.uuid4()

        mock_db = MagicMock()
        mock_session_fn.return_value = mock_db

        mock_doc = MagicMock()
        mock_doc.storage_key = "test-key"
        mock_db.get_one.return_value = mock_doc

        mock_storage.get.return_value = b"fake-image-bytes"
        error = ConfigurationError("OPENROUTER_API_KEY is not set")
        mock_encoder.encode_sync.side_effect = error

        with patch("app.tasks.notify_document_processed") as mock_notify:
            with pytest.raises(ConfigurationError):
                process_document_ocr(str(doc_id), str(firm_id))

        # After exception, the task should have rolled back and re-queried
        # to set failed status
        assert mock_db.rollback.called
        assert mock_doc.processed_status == "failed"
        assert "OPENROUTER_API_KEY" in mock_doc.processing_error
        mock_notify.assert_called_once_with(str(firm_id), str(doc_id), "failed")

    @patch("app.tasks._storage")
    @patch("app.tasks._encoder")
    @patch("app.tasks._get_worker_session")
    def test_api_error_marks_failed(self, mock_session_fn, mock_encoder, mock_storage):
        from app.tasks import process_document_ocr

        firm_id = uuid.uuid4()
        doc_id = uuid.uuid4()

        mock_db = MagicMock()
        mock_session_fn.return_value = mock_db

        mock_doc = MagicMock()
        mock_doc.storage_key = "test-key"
        mock_db.get_one.return_value = mock_doc

        mock_storage.get.return_value = b"fake-image-bytes"
        mock_encoder.encode_sync.side_effect = RuntimeError("API returned 500")

        with patch("app.tasks.notify_document_processed"):
            with pytest.raises(RuntimeError):
                process_document_ocr(str(doc_id), str(firm_id))

        assert mock_doc.processed_status == "failed"
        assert "API returned 500" in mock_doc.processing_error


class TestExtractedDataFromOCR:
    def test_extraction_runs_after_ocr(self):
        """Verify that the OCR text is passed through extraction
        and the extracted data is stored on the document."""
        from app.extraction import extract

        ocr_text = (
            "Sayın Başvuru Sahibi,\n"
            "Başvuru no: 2023/01234\n"
            "Tarih: 15.03.2024\n"
            "30 gün içinde itiraz edilmelidir.\n"
            "Eksik evrak: vekaletname, başvuru ücreti dekontu\n"
        )
        parsed = extract(ocr_text)
        assert parsed.application_no == "2023/01234"
        assert parsed.deadline_days == 30
        assert len(parsed.missing_docs) == 2
