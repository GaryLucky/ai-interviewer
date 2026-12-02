"""Builds the configured speech providers, degrading safely.

A misconfigured or unavailable speech backend must never stop the app from
starting. STT downgrades to typed-only input; TTS downgrades to the browser's
system voice. Both report what actually happened through ``/health``.
"""

from __future__ import annotations

import logging

from app.core.config import Settings
from app.modules.speech.infrastructure.disabled import DisabledSTT
from app.modules.speech.ports import STTProvider, STTUnavailableError, TTSProvider

__all__ = ["create_stt_provider", "create_tts_provider"]

logger = logging.getLogger(__name__)


def create_stt_provider(settings: Settings) -> STTProvider:
    if settings.stt_provider == "disabled":
        return DisabledSTT()

    if settings.stt_provider == "openai_compatible":
        from app.modules.speech.infrastructure.openai_compatible_stt import (
            OpenAICompatibleSTT,
        )

        return OpenAICompatibleSTT(settings)

    # stt_provider == "local"
    try:
        from app.modules.speech.infrastructure.local_sensevoice import LocalSenseVoiceSTT

        return LocalSenseVoiceSTT(settings)
    except STTUnavailableError as exc:
        logger.warning(
            "本地语音转写不可用，已降级为纯文字作答：%s "
            "安装方式：pip install -r requirements-stt.txt，"
            "或改用 STT_PROVIDER=openai_compatible。",
            exc,
        )
        return DisabledSTT(reason=f"本地语音转写不可用：{exc}")
    except ImportError as exc:  # pragma: no cover - defensive
        logger.warning("导入本地语音转写实现失败，已降级为纯文字作答：%s", exc)
        return DisabledSTT(reason="本地语音转写依赖缺失。")


def create_tts_provider(settings: Settings) -> TTSProvider:
    from app.modules.speech.infrastructure.tts import BrowserTTS

    if settings.tts_provider == "browser":
        return BrowserTTS()
    if settings.tts_provider == "melo":
        try:
            import sherpa_onnx  # noqa: F401
        except ImportError:
            logger.warning(
                "sherpa-onnx is unavailable; falling back to browser speech. "
                "Install it with: pip install -r requirements.txt"
            )
            return BrowserTTS()
        from app.modules.speech.infrastructure.tts import MeloTTS

        return MeloTTS(settings)
    try:
        import piper  # noqa: F401
    except ImportError:
        logger.warning(
            "Piper TTS is unavailable; falling back to browser speech. "
            "Install it with: pip install -r requirements.txt"
        )
        return BrowserTTS()
    from app.modules.speech.infrastructure.tts import PiperTTS

    return PiperTTS(settings)
