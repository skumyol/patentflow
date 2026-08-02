import uuid
from abc import ABC, abstractmethod
from pathlib import Path


class Storage(ABC):
    @abstractmethod
    def save(self, key: str, data: bytes) -> None: ...

    @abstractmethod
    def get(self, key: str) -> bytes: ...

    @abstractmethod
    def delete(self, key: str) -> None: ...


class LocalDiskStorage(Storage):
    """MVP implementation. Swap for an S3 implementation of the same
    interface when ADR-0003's revisit trigger fires -- callers never
    change."""

    def __init__(self, root: Path):
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        # key is always a generated uuid-based name (see make_storage_key) --
        # never derived from user-supplied filenames -- so there's no path
        # traversal surface here.
        return self.root / key

    def save(self, key: str, data: bytes) -> None:
        self._path(key).write_bytes(data)

    def get(self, key: str) -> bytes:
        return self._path(key).read_bytes()

    def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)


def make_storage_key(original_filename: str | None) -> str:
    suffix = Path(original_filename).suffix if original_filename else ""
    return f"{uuid.uuid4()}{suffix}"
