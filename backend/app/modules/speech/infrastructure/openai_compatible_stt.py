"""Transcription via any OpenAI-compatible ``/v1/audio/transcriptions``.

Works with a self-hosted whisper.cpp server, Groq, OpenAI, or anything else
speaking that shape. Configured entirely through ``STT_BASE_URL`` /
``STT_API_KEY`` / ``STT_MODEL``, so moving between providers is config only.
"""

from __future__ import annotations

import httpx

from app.core.config import Settings
from app.core.exceptions import UpstreamError
from app.modules.speech.ports import TranscriptionResult

__all__ = ["OpenAICompatibleSTT"]


class OpenAICompatibleSTT:
    name = "openai_compatible"

    def __init__(self, settings: Settings) -> None:
        self._model = settings.stt_model
        self._language = settings.stt_language or None
        self._endpoint = f"{settings.stt_base_url.rstrip('/')}/audio/transcriptions"
        headers = {}
        if settings.stt_api_key:
            headers["Authorization"] = f"Bearer {settings.stt_api_key}"
        self._client = httpx.AsyncClient(
            headers=headers,
            timeout=settings.stt_timeout_seconds,
        )

    async def transcribe(
        self,
        audio: bytes,
        *,
        filename: str = "answer.webm",
        content_type: str = "audio/webm",
    ) -> TranscriptionResult:
        data: dict[str, str] = {"model": self._model, "response_format": "json"}
        if self._language:
            data["language"] = self._language

        try:
            response = await self._client.post(
                self._endpoint,
                files={"file": (filename, audio, content_type)},
                data=data,
            )
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            detail = exc.response.text[:300]
            raise UpstreamError(
                f"语音转写服务返回 {exc.response.status_code}：{detail}"
            ) from exc
        except httpx.HTTPError as exc:
            raise UpstreamError(f"无法连接语音转写服务：{exc}") from exc

        try:
            text = (response.json().get("text") or "").strip()
        except ValueError as exc:
            raise UpstreamError("语音转写服务返回了无法解析的内容。") from exc

        return TranscriptionResult(text=text, provider=self.name, language=self._language)

    async def aclose(self) -> None:
        await self._client.aclose()
