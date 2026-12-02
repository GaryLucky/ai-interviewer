"""Compatibility exports; document parsing is owned by materials."""
from app.modules.materials.infrastructure.parsers.unstructured import (
    ExtractionResult, SUPPORTED_EXTENSIONS, extract_text,
)

__all__ = ["ExtractionResult", "SUPPORTED_EXTENSIONS", "extract_text"]
