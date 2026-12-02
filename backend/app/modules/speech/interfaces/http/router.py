"""Speech endpoints.

Transcription runs on the backend on purpose: Electron ships without Google's
speech API keys, so the renderer's ``webkitSpeechRecognition`` fails with a
bare ``network`` error. See :mod:`app.modules.speech.ports`.

None of this is on the critical path — typed answers always work, so an
unavailable transcriber degrades the experience without blocking it.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, Response, UploadFile
from starlette.concurrency import run_in_threadpool

from app.interfaces.http.dependencies import get_settings_dep, get_stt_provider, get_tts_provider
from app.core.config import Settings
from app.core.exceptions import InvalidRequestError, NotAvailableError
from app.modules.speech.interfaces.http.schemas import SynthesizeRequest, TranscribeResponse
from app.modules.speech.ports import STTProvider, TTSProvider

__all__ = ["router"]

router = APIRouter(prefix="/speech", tags=["speech"])


@router.post("/transcribe", response_model=TranscribeResponse)
async def transcribe(
    file: UploadFile = File(...),
    stt: STTProvider = Depends(get_stt_provider),
    settings: Settings = Depends(get_settings_dep),
) -> TranscribeResponse:
    """Transcribe one answer recording.

    Returns 501 when transcription is not configured on this deployment; the
    client reads ``/health`` up front and normally avoids calling this at all.
    """
    audio = await file.read(settings.max_upload_bytes + 1)
    if len(audio) > settings.max_upload_bytes:
        raise InvalidRequestError(
            "录音文件过大，请改用文字作答。",
            details={"max_bytes": settings.max_upload_bytes},
        )
    if not audio:
        raise InvalidRequestError("录音文件是空的。")

    result = await stt.transcribe(
        audio,
        filename=file.filename or "answer.webm",
        content_type=file.content_type or "audio/webm",
    )
    return TranscribeResponse(
        text=result.text,
        provider=result.provider,
        language=result.language,
        duration_seconds=result.duration_seconds,
        is_empty=not result.text.strip(),
    )


@router.post("/synthesize")
async def synthesize(
    payload: SynthesizeRequest,
    tts: TTSProvider = Depends(get_tts_provider),
) -> Response:
    """Generate a WAV question with the configured local voice."""
    if tts.name == "browser":
        raise NotAvailableError(
            "本地语音模型不可用，客户端将改用系统语音。",
            details={"tts_provider": tts.name},
        )
    audio = await run_in_threadpool(tts.synthesize, payload.text)
    return Response(
        content=audio,
        media_type="audio/wav",
        headers={"X-TTS-Provider": tts.name, "Cache-Control": "no-store"},
    )
