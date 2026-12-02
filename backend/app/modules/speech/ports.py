"""Provider-neutral speech interfaces.

Both ports live with the speech context rather than in the shared
``app/application/ports`` package: the LLM port is shared by several contexts
(interviews, materials, settings), while nothing outside ``modules.speech``
depends on STT or TTS. Keeping them here makes the module's boundary explicit
without inventing a domain layer that has no entities.

Why transcription runs on the backend: Electron ships without Google's speech
API keys, so the renderer's ``webkitSpeechRecognition`` fails with a bare
``network`` error and no usable message. Doing STT server-side makes the
behaviour identical in Electron, in a plain browser tab, and in tests.

Typed answers remain the guaranteed input path — the spec requires it, and it
is also what makes the app work with ``STT_PROVIDER=disabled``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable

__all__ = [
    "STTProvider",
    "STTUnavailableError",
    "TTSProvider",
    "TranscriptionResult",
]


class STTUnavailableError(RuntimeError):
    """The configured provider cannot be constructed on this machine.

    Carries a human-readable reason so the factory can degrade to
    :class:`~app.modules.speech.infrastructure.disabled.DisabledSTT` and still
    report *why* through ``/health``.
    """


@dataclass(frozen=True)
class TranscriptionResult:
    text: str
    provider: str
    language: str | None = None
    duration_seconds: float | None = None


@runtime_checkable
class STTProvider(Protocol):
    """Structural type for speech-to-text backends."""

    #: Identifier reported by ``/health``; "disabled" means the client should
    #: hide the record button and offer typing only.
    name: str

    async def transcribe(
        self,
        audio: bytes,
        *,
        filename: str = "answer.webm",
        content_type: str = "audio/webm",
    ) -> TranscriptionResult:
        """Transcribe one recording.

        Raises:
            app.core.exceptions.NotAvailableError: provider is disabled.
            app.core.exceptions.UpstreamError: the backend failed. Safe to
                retry — the client keeps the audio until it succeeds.
        """
        ...

    async def aclose(self) -> None:
        """Release held resources. Safe to call more than once."""
        ...


@runtime_checkable
class TTSProvider(Protocol):
    """Structural type for text-to-speech backends."""

    name: str

    def synthesize(self, text: str) -> bytes: ...

    async def aclose(self) -> None: ...
