"""JD-image extraction tests — spec §F1 / the image-upload requirement."""

from __future__ import annotations

import pytest

from app.modules.materials.interfaces.http.router import _detect_media_type

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 32
GIF = b"GIF89a" + b"\x00" * 32
WEBP = b"RIFF" + b"\x00\x00\x00\x00" + b"WEBP" + b"\x00" * 32


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        (PNG, "image/png"),
        (JPEG, "image/jpeg"),
        (GIF, "image/gif"),
        (WEBP, "image/webp"),
    ],
)
def test_detects_supported_image_types(data: bytes, expected: str) -> None:
    assert _detect_media_type(data) == expected


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"not an image at all",
        b"%PDF-1.7",  # a PDF is a document, not an image
        b"RIFF\x00\x00\x00\x00AVI ",  # RIFF container, but not WEBP
    ],
)
def test_rejects_non_images(data: bytes) -> None:
    """Detected by magic bytes, so a renamed .txt cannot slip through."""
    assert _detect_media_type(data) is None
