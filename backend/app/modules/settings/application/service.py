"""Read, validate and apply the in-app model configuration.

Two properties this module has to guarantee, because the alternative is
confusing in a way that is hard to debug from the UI:

1. **The running provider is only swapped on success.** Everything is validated
   by *constructing* a candidate ``Settings`` first; a bad key, a missing base
   URL or an unknown provider raises before anything is written or swapped, so
   a failed save leaves the app exactly as it was. Saving a broken config that
   then 401s on every question would look like the app broke rather than the
   configuration.

2. **The API key flows in one direction only.** It can be written, never read
   back — see ``schemas.py``.
"""

from __future__ import annotations

import logging
import time
from pathlib import Path
from collections.abc import Callable
from typing import Any

from app.core.config import _PROVIDER_DEFAULTS, Settings
from app.core.exceptions import InvalidRequestError
from app.core.model_config import (
    clear_overrides,
    config_file_path,
    read_overrides,
    write_overrides,
)
from app.application.ports.llm import (
    GenerationRequest,
    LLMError,
    LLMProvider,
)
from app.modules.settings.application.contracts import (
    ModelConfigResponse,
    ModelConfigUpdate,
    ProviderPreset,
    TestResult,
)

__all__ = ["ModelConfigService"]

logger = logging.getLogger(__name__)

#: Offered in the form, in display order. `openai_compatible` is the escape
#: hatch for any other gateway, which is why its base URL is required.
_PRESETS: tuple[ProviderPreset, ...] = (
    ProviderPreset(
        id="deepseek",
        label="DeepSeek",
        default_base_url=_PROVIDER_DEFAULTS["deepseek"]["base_url"],
        default_model=_PROVIDER_DEFAULTS["deepseek"]["model"],
    ),
    ProviderPreset(
        id="openai",
        label="OpenAI",
        default_base_url=_PROVIDER_DEFAULTS["openai"]["base_url"],
        default_model=_PROVIDER_DEFAULTS["openai"]["model"],
    ),
    ProviderPreset(
        id="anthropic",
        label="Claude (Anthropic)",
        default_base_url="",
        default_model=_PROVIDER_DEFAULTS["anthropic"]["model"],
    ),
    ProviderPreset(
        id="openai_compatible",
        label="其他 OpenAI 兼容接口",
        default_base_url="",
        default_model="",
    ),
    ProviderPreset(
        id="echo",
        label="离线预设（无需 Key）",
        default_base_url="",
        default_model="echo",
        model_required=False,
    ),
)

#: A deliberately trivial schema for the connectivity probe. Shaped like the
#: real ones (json_object + local validation) so it exercises the same code
#: path a real generation would.
_PROBE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {"ok": {"type": "boolean"}},
    "required": ["ok"],
    "additionalProperties": False,
}
_PROBE_SCHEMA_NAME = "connectivity_probe"


def _mask(key: str) -> str:
    """Last four characters only — enough to recognise, not enough to use."""
    return f"…{key[-4:]}" if len(key) >= 4 else ("…" if key else "")


class ModelConfigService:
    def __init__(
        self,
        settings: Settings,
        provider_factory: Callable[[Settings], LLMProvider],
    ) -> None:
        self._settings = settings
        self._provider_factory = provider_factory

    # ------------------------------------------------------------------
    # Read
    # ------------------------------------------------------------------

    def describe(self) -> ModelConfigResponse:
        current = self._settings
        provider = self._provider_factory(current)
        overlay = read_overrides(config_file_path(current))
        return ModelConfigResponse(
            provider=current.llm_provider,
            model=current.llm_model,
            base_url=current.llm_base_url,
            api_key_set=bool(current.llm_api_key),
            api_key_hint=_mask(current.llm_api_key),
            supports_images=provider.supports_images,
            supports_images_overridden=current.llm_supports_images is not None,
            request_timeout_seconds=current.llm_request_timeout_seconds,
            max_attempts=current.llm_max_attempts,
            default_effort=current.llm_default_effort,
            overridden_by_file=bool(overlay),
            config_path=str(config_file_path(current)),
            presets=list(_PRESETS),
        )

    # ------------------------------------------------------------------
    # Write
    # ------------------------------------------------------------------

    def build_candidate(
        self, update: ModelConfigUpdate, *, for_save: bool = True
    ) -> tuple[Settings, dict[str, Any]]:
        """Validate an update and return the candidate settings plus the overlay.

        Args:
            for_save: True when the result will actually be persisted. The
                probe path passes False, because testing a provider before
                entering its key is a legitimate thing to do.

        Raises:
            InvalidRequestError: the update would not produce a usable
                configuration. Nothing is written and nothing is swapped.
        """
        current = self._settings

        # Changing provider without supplying a key would silently carry the
        # *previous* provider's key across, producing a configuration that
        # saves cleanly and then 401s on every question. Caught rather than
        # discovered mid-interview — I hit exactly this while smoke testing,
        # which is why the check exists. `echo` is exempt: it needs no key.
        needs_key_switch = (
            for_save
            and update.provider != current.llm_provider
            and update.provider != "echo"
            and not update.api_key
        )
        if needs_key_switch:
            raise InvalidRequestError(
                f"切换到 {update.provider} 需要重新填写 API Key。",
                details={"field": "api_key"},
            )

        # Start from the *currently effective* values (env + any existing
        # overlay) so fields the form does not expose survive a save.
        values: dict[str, Any] = dict(current.model_dump())
        values["llm_provider"] = update.provider

        # Empty model/base URL means "use this provider's default", which is
        # also what makes switching provider in the form behave sensibly: the
        # validator below fills the right defaults instead of carrying the old
        # provider's model across.
        values["llm_model"] = update.model.strip()
        values["llm_base_url"] = update.base_url.strip()

        # Only overwrite the key when one was actually supplied. Leaving the
        # field blank means "keep the key I already have", which is what lets
        # the form be used without ever echoing the secret back.
        if update.api_key:
            values["llm_api_key"] = update.api_key.strip()

        if update.supports_images is not None:
            values["llm_supports_images"] = update.supports_images
        if update.request_timeout_seconds is not None:
            values["llm_request_timeout_seconds"] = update.request_timeout_seconds
        if update.max_attempts is not None:
            values["llm_max_attempts"] = update.max_attempts
        if update.default_effort is not None:
            values["llm_default_effort"] = update.default_effort

        try:
            # Constructing re-runs the provider-default and credential
            # validators — which `model_copy` would skip, letting an unusable
            # config through unvalidated.
            candidate = Settings(**values)
        except ValueError as exc:
            raise InvalidRequestError(str(exc), details={"field": "model_config"}) from exc

        overlay: dict[str, Any] = {
            "llm_provider": candidate.llm_provider,
            "llm_model": candidate.llm_model,
            "llm_base_url": candidate.llm_base_url,
            "llm_supports_images": candidate.llm_supports_images,
            "llm_request_timeout_seconds": candidate.llm_request_timeout_seconds,
            "llm_max_attempts": candidate.llm_max_attempts,
            "llm_default_effort": candidate.llm_default_effort,
        }
        # Persisted only when the user typed one, so a key that came from .env
        # is not copied into a second file.
        if update.api_key:
            overlay["llm_api_key"] = update.api_key.strip()

        return candidate, overlay

    def persist(self, overlay: dict[str, Any]) -> Path:
        # The path must come from settings, not the module default, or a
        # `model_config_path` override is silently ignored and the file lands
        # in the repo root instead. (Found by testing with a temp path and
        # watching it write to the real one.)
        return write_overrides(overlay, config_file_path(self._settings))

    def clear(self) -> bool:
        """Drop the overlay so the app falls back to .env."""
        return clear_overrides(config_file_path(self._settings))

    # ------------------------------------------------------------------
    # Connectivity probe
    # ------------------------------------------------------------------

    async def test(self, update: ModelConfigUpdate) -> TestResult:
        """Run one tiny generation against the given configuration.

        Worth having: this upstream silently swallows a large fraction of
        requests under load, so "test the connection" turns a mysterious
        mid-interview failure into an immediate, specific answer.
        """
        candidate, _ = self.build_candidate(update, for_save=False)

        if candidate.llm_provider == "echo":
            return TestResult(
                ok=True,
                elapsed_seconds=0.0,
                model="echo",
                message="当前是离线预设模式，不调用外部模型，无需测试连接。",
            )

        provider = self._provider_factory(candidate)
        started = time.monotonic()
        try:
            await provider.generate_structured(
                GenerationRequest(
                    system="你是连通性测试。只输出 JSON。",
                    task='返回 {"ok": true}。',
                    messages=[{"role": "user", "content": "ping"}],
                    schema=_PROBE_SCHEMA,
                    schema_name=_PROBE_SCHEMA_NAME,
                    model=candidate.llm_model,
                    effort="low",
                    max_tokens=512,
                    # A probe should answer quickly or not at all; inheriting
                    # the interview's five-attempt budget would make a failing
                    # test look like a hang.
                    timeout_seconds=min(candidate.llm_request_timeout_seconds, 20.0),
                    max_attempts=1,
                )
            )
        except LLMError as exc:
            return TestResult(
                ok=False,
                elapsed_seconds=time.monotonic() - started,
                model=candidate.llm_model,
                message=str(exc),
            )
        finally:
            await provider.aclose()

        return TestResult(
            ok=True,
            elapsed_seconds=time.monotonic() - started,
            model=candidate.llm_model,
            message="连接正常，模型已返回有效结果。",
        )
