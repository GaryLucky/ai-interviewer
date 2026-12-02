"""Application data contracts for the in-app model configuration.

The API key is the interesting part. It is write-only: the client may send one,
but no response ever contains it — reads report ``api_key_set`` and the last
four characters so the user can tell *which* key is loaded without the key
itself travelling back through the renderer, devtools, or any log.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.core.config import LLMProviderName

__all__ = [
    "ModelConfigResponse",
    "ModelConfigUpdate",
    "ProviderPreset",
    "TestResult",
]


class ProviderPreset(BaseModel):
    """A provider the form can offer, with its default endpoint."""

    id: str
    label: str
    default_base_url: str
    default_model: str
    #: False when the app cannot guess a model and the user must type one.
    model_required: bool = True


class ModelConfigResponse(BaseModel):
    provider: str
    model: str
    base_url: str
    #: True when a key is loaded. The key itself is never returned.
    api_key_set: bool = False
    #: Last four characters, purely so the user can recognise which key it is.
    api_key_hint: str = ""
    supports_images: bool
    #: True when supports_images came from the manual switch rather than the
    #: capability table, so the form can show it as "overridden".
    supports_images_overridden: bool = False
    request_timeout_seconds: float
    max_attempts: int
    default_effort: str
    #: True when a .model-config.json overlay is in effect.
    overridden_by_file: bool = False
    #: Where the overlay is written, so the UI can tell the user.
    config_path: str = ""
    presets: list[ProviderPreset] = Field(default_factory=list)


class ModelConfigUpdate(BaseModel):
    #: Constrained here so an unknown provider is a clean 422 naming the
    #: allowed values, rather than a pydantic-settings dump from three
    #: layers down.
    provider: LLMProviderName
    model: str = ""
    base_url: str = ""
    #: Omit or leave empty to keep the currently stored key unchanged. This is
    #: what makes the form usable without ever echoing the secret back.
    api_key: str | None = None
    supports_images: bool | None = None
    request_timeout_seconds: float | None = None
    max_attempts: int | None = None
    default_effort: str | None = None


class TestResult(BaseModel):
    ok: bool
    #: Round-trip time of the probe call.
    elapsed_seconds: float
    model: str
    message: str
