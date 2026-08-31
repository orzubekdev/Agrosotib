"""Message attachment upload + signed-URL serving (Phase 14 spec §16-19).

Validation mirrors `ProductImageService` exactly (declared content-type +
magic-byte sniff, server-generated filename — spec §17's "Filenamega
ishonma") but storage and serving deliberately differ: product images are
public marketplace content served from the `/media` static mount;
attachments are private to a conversation's participants, saved under a
*separate*, non-statically-mounted directory and only ever handed out as a
short-lived signed URL (`attachment_url_expire_seconds`) — never a plain
public path.
"""

import hashlib
import hmac
import time
import uuid
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import (
    AttachmentNotFoundError,
    AttachmentTooLargeError,
    InvalidAttachmentSignatureError,
    InvalidAttachmentTypeError,
)
from app.models.message_attachment import MessageAttachment
from app.repositories.message_attachment_repository import MessageAttachmentRepository

_ALLOWED_TYPES: dict[str, str] = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
}

_MAGIC_BYTES: dict[str, tuple[bytes, ...]] = {
    "image/jpeg": (b"\xff\xd8\xff",),
    "image/png": (b"\x89PNG\r\n\x1a\n",),
    "image/webp": (b"RIFF",),
}


def _sniff_matches(content: bytes, content_type: str) -> bool:
    signatures = _MAGIC_BYTES.get(content_type)
    if signatures is None:
        return False
    if not any(content.startswith(sig) for sig in signatures):
        return False
    if content_type == "image/webp":
        return content[8:12] == b"WEBP"
    return True


def _attachments_root() -> Path:
    settings = get_settings()
    root = Path(settings.media_root).parent / "attachments"
    root.mkdir(parents=True, exist_ok=True)
    return root


def sign_attachment_url(attachment_id: uuid.UUID) -> str:
    """`{path}?expires=<unix_ts>&sig=<hmac>` — verified in the serving
    endpoint (spec §19). HMAC over `f"{attachment_id}:{expires}"` with the
    app's JWT secret (already the project's one long-lived server secret,
    same reuse the pickup/delivery-code hashing already leans on)."""
    settings = get_settings()
    expires = int(time.time()) + settings.attachment_url_expire_seconds
    sig = hmac.new(
        settings.jwt_secret_key.encode(), f"{attachment_id}:{expires}".encode(), hashlib.sha256
    ).hexdigest()
    return f"/api/v1/attachments/{attachment_id}?expires={expires}&sig={sig}"


def verify_attachment_signature(attachment_id: uuid.UUID, expires: int, sig: str) -> bool:
    settings = get_settings()
    if int(time.time()) > expires:
        return False
    expected = hmac.new(
        settings.jwt_secret_key.encode(), f"{attachment_id}:{expires}".encode(), hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected, sig)


class AttachmentService:
    def __init__(self, db: Session):
        self.db = db
        self.settings = get_settings()
        self.attachments = MessageAttachmentRepository(db)

    def save(
        self, message_id: uuid.UUID, *, content_type: str, content: bytes
    ) -> MessageAttachment:
        extension = _ALLOWED_TYPES.get(content_type)
        if extension is None:
            raise InvalidAttachmentTypeError("Only JPG, PNG, and WEBP images are allowed")
        if len(content) > self.settings.max_attachment_size_bytes:
            limit_mb = self.settings.max_attachment_size_bytes // 1_000_000
            raise AttachmentTooLargeError(f"Attachment exceeds the {limit_mb}MB limit")
        if not _sniff_matches(content, content_type):
            raise InvalidAttachmentTypeError("File content does not match its declared image type")

        storage_key = f"{uuid.uuid4().hex}.{extension}"
        (_attachments_root() / storage_key).write_bytes(content)

        attachment = MessageAttachment(
            message_id=message_id,
            storage_key=storage_key,
            content_type=content_type,
            file_size=len(content),
        )
        self.db.add(attachment)
        self.db.flush()
        return attachment

    def get_file(self, attachment_id: uuid.UUID, *, expires: int, sig: str) -> tuple[bytes, str]:
        if not verify_attachment_signature(attachment_id, expires, sig):
            raise InvalidAttachmentSignatureError("This attachment link has expired or is invalid")
        attachment = self.attachments.get(attachment_id)
        if attachment is None:
            raise AttachmentNotFoundError("Attachment not found")
        path = _attachments_root() / attachment.storage_key
        if not path.exists():
            raise AttachmentNotFoundError("Attachment not found")
        return path.read_bytes(), attachment.content_type
