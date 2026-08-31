"""File storage for product images. `local` (default, dev) saves to disk
under MEDIA_ROOT and is served via the `/media` static mount in app.main.
Swap STORAGE_BACKEND=s3 once real object storage is wired up —
ProductImageService talks only to this interface, so it doesn't change."""

import uuid
from pathlib import Path
from typing import Protocol

from app.core.config import get_settings


class StorageBackend(Protocol):
    def save(self, content: bytes, extension: str) -> str:
        """Returns the public URL. `extension` is server-determined (from the
        validated MIME type) — never derived from a client-supplied filename."""
        ...

    def delete(self, url: str) -> None: ...

    def read(self, url: str) -> bytes:
        """Reads back a previously-saved file's raw bytes (Phase 17 spec
        §64 — a bulk-import job re-reads its own uploaded CSV when the
        background job runs)."""
        ...


class LocalStorageBackend:
    def __init__(self, media_root: Path, public_base_url: str):
        self.media_root = media_root
        self.public_base_url = public_base_url.rstrip("/")
        self.media_root.mkdir(parents=True, exist_ok=True)

    def save(self, content: bytes, extension: str) -> str:
        stored_name = f"{uuid.uuid4().hex}.{extension}"
        (self.media_root / stored_name).write_bytes(content)
        return f"{self.public_base_url}/{stored_name}"

    def delete(self, url: str) -> None:
        stored_name = url.rsplit("/", 1)[-1]
        path = self.media_root / stored_name
        if path.exists():
            path.unlink()

    def read(self, url: str) -> bytes:
        stored_name = url.rsplit("/", 1)[-1]
        return (self.media_root / stored_name).read_bytes()


class S3StorageBackend:
    """Placeholder — not implemented in Phase 6 (spec: local/S3-compatible
    storage both acceptable for MVP). Swap STORAGE_BACKEND=s3 once a real
    bucket + credentials are configured."""

    def save(self, content: bytes, extension: str) -> str:
        raise NotImplementedError("STORAGE_BACKEND=s3 selected but S3 storage isn't wired up yet")

    def delete(self, url: str) -> None:
        raise NotImplementedError("STORAGE_BACKEND=s3 selected but S3 storage isn't wired up yet")

    def read(self, url: str) -> bytes:
        raise NotImplementedError("STORAGE_BACKEND=s3 selected but S3 storage isn't wired up yet")


def get_storage_backend() -> StorageBackend:
    settings = get_settings()
    if settings.storage_backend == "s3":
        return S3StorageBackend()
    return LocalStorageBackend(Path(settings.media_root), f"{settings.public_base_url}/media")
