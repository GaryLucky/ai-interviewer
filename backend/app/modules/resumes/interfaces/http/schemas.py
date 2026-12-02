"""Wire shapes for resume extraction."""

from __future__ import annotations

from pydantic import BaseModel, Field

__all__ = ["ExtractResponse"]


class ExtractResponse(BaseModel):
    """Extracted resume text, for the user to check before starting.

    Spec §F1: extraction result is shown for confirmation, and when nothing
    was extracted the UI offers the paste route. ``needs_manual_input`` is
    that signal — it is a normal outcome, not an error.
    """

    text: str
    warnings: list[str] = Field(default_factory=list)
    filename: str = ""
    character_count: int = 0
    #: True when extraction produced nothing usable.
    needs_manual_input: bool = False
