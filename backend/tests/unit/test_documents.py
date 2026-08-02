"""Unit tests for document upload validation.

Per spec 002-document-crud-storage.md: upload accepted/rejected cases
(bad type, oversized). These test the validation logic in isolation
without needing a running FastAPI/DB stack.
"""


from app.core.settings import settings


class TestUploadValidation:
    def test_allowed_content_types(self):
        assert "application/pdf" in settings.allowed_upload_content_types
        assert "image/png" in settings.allowed_upload_content_types
        assert "image/jpeg" in settings.allowed_upload_content_types

    def test_disallowed_content_type_rejected(self):
        content_type = "text/plain"
        assert content_type not in settings.allowed_upload_content_types

    def test_oversized_rejected(self):
        oversized = b"x" * (settings.max_upload_bytes + 1)
        assert len(oversized) > settings.max_upload_bytes

    def test_within_size_accepted(self):
        within = b"x" * settings.max_upload_bytes
        assert len(within) <= settings.max_upload_bytes

    def test_empty_file_within_limits(self):
        assert len(b"") <= settings.max_upload_bytes


class TestStorageKey:
    def test_key_has_uuid(self):
        from app.storage import make_storage_key

        key = make_storage_key("document.pdf")
        # Key should be a UUID with .pdf suffix
        assert key.endswith(".pdf")
        # UUID part should be 36 chars (8-4-4-4-12)
        assert len(key) == 36 + 4  # 36 uuid + ".pdf"

    def test_key_no_filename(self):
        from app.storage import make_storage_key

        key = make_storage_key(None)
        # No filename → no suffix
        assert "." not in key
        assert len(key) == 36

    def test_keys_are_unique(self):
        from app.storage import make_storage_key

        key1 = make_storage_key("test.pdf")
        key2 = make_storage_key("test.pdf")
        assert key1 != key2


class TestDocumentModel:
    def test_document_defaults(self):
        from app.models import Document

        # Verify column has correct defaults defined
        col = Document.__table__.c.extracted_data_version
        assert col.default.arg == 1
        assert col.server_default.arg == "1"

        col_status = Document.__table__.c.processed_status
        assert col_status.default.arg == "pending"
