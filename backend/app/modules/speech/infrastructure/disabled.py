"""The always-available fallback: transcription is switched off.

Selected when the configured backend cannot be built (missing optional
dependency, no model, unreachable endpoint) or when explicitly configured.
The app stays fully usable — the client offers typing instead, which the spec
requires to be available regardless.
"""

from __future__ import annotations

from app.core.exceptions import NotAvailableError
from app.modules.speech.ports import TranscriptionResult

__all__ = ["DisabledSTT"]


class DisabledSTT:
    name = "disabled"

    def __init__(self, reason: str = "语音转写未启用。") -> None:
        self.reason = reason

    async def transcribe(
        self,
        audio: bytes,
        *,
        filename: str = "answer.webm",
        content_type: str = "audio/webm",
    ) -> TranscriptionResult:
        raise NotAvailableError(
            f"{self.reason} 你可以直接输入文字作答，面试流程不受影响。",
            details={"hint": "type_instead"},
        )

    async def aclose(self) -> None:
        return None
