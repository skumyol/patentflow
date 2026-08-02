"""Unit tests for LocalDiskStorage (spec 002).

Round-trips save→get→delete correctly.
"""

from pathlib import Path

from app.storage import LocalDiskStorage, make_storage_key


def test_storage_roundtrip(tmp_path: Path):
    storage = LocalDiskStorage(tmp_path)
    key = make_storage_key("test.pdf")
    data = b"test file content"

    storage.save(key, data)
    assert storage.get(key) == data
    storage.delete(key)
    assert not (tmp_path / key).exists()


def test_storage_delete_missing_ok(tmp_path: Path):
    storage = LocalDiskStorage(tmp_path)
    storage.delete("nonexistent_key")  # should not raise


def test_make_storage_key_has_uuid():
    key = make_storage_key("document.pdf")
    assert key.endswith(".pdf")
    assert len(key) > len(".pdf")


def test_make_storage_key_no_filename():
    key = make_storage_key(None)
    assert "." not in key
    assert len(key) == 36  # uuid4 string length
