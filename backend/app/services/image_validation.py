"""Shared image upload validation (Phase 6 spec §45, extended Phase 16
§75) — content-type allowlist plus magic-byte sniffing, so a relabelled
malicious file can't slip through on a client-declared content-type alone.
Used by `ProductImageService` and the delivery proof-of-delivery upload;
kept in one place so a future fix to the sniffing rules applies everywhere
a raw upload is accepted, not just wherever someone remembered to copy it.
"""

from app.core.exceptions import ImageTooLargeError, InvalidImageTypeError

ALLOWED_IMAGE_TYPES: dict[str, str] = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
}

_MAGIC_BYTES: dict[str, tuple[bytes, ...]] = {
    "image/jpeg": (b"\xff\xd8\xff",),
    "image/png": (b"\x89PNG\r\n\x1a\n",),
    "image/webp": (b"RIFF",),  # bytes 8-12 == b"WEBP", checked separately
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


def validate_image(*, content_type: str, content: bytes, max_bytes: int) -> str:
    """Returns the file extension to store under, or raises
    `InvalidImageTypeError`/`ImageTooLargeError`."""
    extension = ALLOWED_IMAGE_TYPES.get(content_type)
    if extension is None:
        raise InvalidImageTypeError("Only JPG, PNG, and WEBP images are allowed")
    if len(content) > max_bytes:
        raise ImageTooLargeError(f"Image exceeds the {max_bytes // 1_000_000}MB limit")
    if not _sniff_matches(content, content_type):
        raise InvalidImageTypeError("File content does not match its declared image type")
    return extension
