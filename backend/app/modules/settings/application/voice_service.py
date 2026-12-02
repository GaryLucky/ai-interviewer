"""Read and persist the configured local speech synthesis provider."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from app.core.config import Settings
from app.core.exceptions import InvalidRequestError
from app.core.voice_config import (
    clear_voice_overrides,
    read_voice_overrides,
    voice_config_file_path,
    write_voice_overrides,
)
from app.modules.settings.application.voice_contracts import VoiceConfigResponse, VoiceConfigUpdate

__all__ = ["VoiceConfigService"]


class VoiceConfigService:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def describe(self) -> VoiceConfigResponse:
        current = self._settings
        overlay = read_voice_overrides(voice_config_file_path(current))
        return VoiceConfigResponse(
            provider=current.tts_provider,
            model_path=current.tts_model_path,
            speed=current.tts_speed,
            overridden_by_file=bool(overlay),
            config_path=str(voice_config_file_path(current)),
        )

    def build_candidate(
        self, update: VoiceConfigUpdate
    ) -> tuple[Settings, dict[str, Any]]:
        values = dict(self._settings.model_dump())
        values.update(
            {
                "tts_provider": update.provider,
                "tts_model_path": update.model_path.strip(),
                "tts_speed": update.speed,
            }
        )
        try:
            candidate = Settings(**values)
        except ValueError as exc:
            raise InvalidRequestError(
                str(exc), details={"field": "voice_config"}
            ) from exc
        return candidate, {
            "tts_provider": candidate.tts_provider,
            "tts_model_path": candidate.tts_model_path,
            "tts_speed": candidate.tts_speed,
        }

    def persist(self, overlay: dict[str, Any]) -> Path:
        return write_voice_overrides(overlay, voice_config_file_path(self._settings))

    def clear(self) -> bool:
        return clear_voice_overrides(voice_config_file_path(self._settings))
