"""Image magic-byte sniffing — pure function, no DB/storage required
(Phase 6 spec §12, §45: content-type header alone isn't trusted)."""

from app.services.image_validation import _sniff_matches

JPEG_HEADER = b"\xff\xd8\xff\xe0\x00\x10JFIF"
PNG_HEADER = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
WEBP_HEADER = b"RIFF\x00\x00\x00\x00WEBPVP8 "


def test_jpeg_signature_matches_jpeg_type():
    assert _sniff_matches(JPEG_HEADER, "image/jpeg") is True


def test_png_signature_matches_png_type():
    assert _sniff_matches(PNG_HEADER, "image/png") is True


def test_webp_signature_matches_webp_type():
    assert _sniff_matches(WEBP_HEADER, "image/webp") is True


def test_mismatched_signature_is_rejected():
    """A PNG file relabelled as image/jpeg must not pass."""
    assert _sniff_matches(PNG_HEADER, "image/jpeg") is False


def test_riff_without_webp_marker_is_rejected():
    fake_riff = b"RIFF\x00\x00\x00\x00AVI "
    assert _sniff_matches(fake_riff, "image/webp") is False


def test_unsupported_content_type_is_rejected():
    assert _sniff_matches(JPEG_HEADER, "application/pdf") is False


def test_arbitrary_bytes_are_rejected():
    assert _sniff_matches(b"not an image at all", "image/jpeg") is False
