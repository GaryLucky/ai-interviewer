"""Application data contracts for local voice configuration."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.core.config import TTSProviderName

__all__ = ["VoiceConfigResponse", "VoiceConfigUpdate", "VoicePreviewRequest"]


class VoiceConfigUpdate(BaseModel):
    provider: TTSProviderName
    model_path: str = ""
    speed: float = Field(default=1.0, ge=0.5, le=2.0)


class VoiceConfigResponse(VoiceConfigUpdate):
    overridden_by_file: bool = False
    config_path: str = ""


class VoicePreviewRequest(BaseModel):
    config: VoiceConfigUpdate
    text: str = Field(min_length=1, max_length=500)
