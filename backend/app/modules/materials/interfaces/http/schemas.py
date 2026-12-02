"""Wire shapes for material extraction from images."""

from __future__ import annotations

from pydantic import BaseModel, Field

__all__ = ["ImageTextResponse"]


class ImageTextResponse(BaseModel):
    """Text read out of an uploaded image (e.g. a job-posting screenshot)."""

    text: str
    warnings: list[str] = Field(default_factory=list)
    filename: str = ""
    character_count: int = 0
    #: True when nothing usable was read — the client keeps the paste box in
    #: view rather than pretending the upload succeeded.
    needs_manual_input: bool = False
    #: Which model performed the extraction, surfaced for debugging.
    model: str = ""
