"""Wire shapes for the speech endpoints."""

from __future__ import annotations

from pydantic import BaseModel, Field

__all__ = ["SynthesizeRequest", "TranscribeResponse"]


class TranscribeResponse(BaseModel):
    """Transcription of one recording.

    The text is a *draft*: the client shows it in an editable box and the user
    confirms before submitting. That is what makes an imperfect transcript
    harmless — it never reaches the report unedited.
    """

    text: str
    provider: str
    language: str | None = None
    duration_seconds: float | None = None
    #: True when the provider returned nothing usable (silence, noise).
    #: The client prompts the user to retry or type instead.
    is_empty: bool = False


class SynthesizeRequest(BaseModel):
    """Text to render with the local interview voice."""

    text: str = Field(min_length=1)
    voice: str | None = None
