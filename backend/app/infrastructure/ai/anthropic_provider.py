"""Claude provider.

Three API details drive the shape of this file:

**Structured output, not prose parsing.** ``output_config.format`` constrains
the response to the caller's JSON Schema, so question and report generation
return validated objects instead of text that has to be regex'd apart.

**Prompt caching across call types.** Every call in a session sends
byte-identical ``system`` text (persona + rules + JD + resume) with the cache
breakpoint at its end, and the per-call instruction in a second block *after*
the breakpoint. That is what makes the three call types share one cached
prefix instead of re-billing the JD and resume on every turn.

**Effort, not thinking budgets.** ``output_config.effort`` scales reasoning
depth per call site — cheap for the follow-up routing decision, deeper for the
final report. Sampling parameters (``temperature``/``top_p``/``top_k``) are
rejected by Claude Opus 5, so they are never sent.
"""

from __future__ import annotations

import base64
import json
import logging
from typing import Any

import anthropic

from app.core.config import Settings
from app.application.ports.llm import (
    GenerationRequest,
    GenerationResult,
    LLMError,
)

__all__ = ["AnthropicProvider"]

logger = logging.getLogger(__name__)

#: Above this, a non-streaming request risks an SDK HTTP timeout. Reports are
#: the only large output; anything raised past this streams instead.
_STREAM_THRESHOLD = 16000


class AnthropicProvider:
    name = "anthropic"
    supports_images = True

    def __init__(self, settings: Settings) -> None:
        kwargs: dict[str, Any] = {
            "api_key": settings.llm_api_key,
            "timeout": settings.llm_request_timeout_seconds,
        }
        if settings.llm_base_url:
            kwargs["base_url"] = settings.llm_base_url
        self._client = anthropic.AsyncAnthropic(**kwargs)
        self._default_model = settings.llm_model

    async def generate_structured(self, request: GenerationRequest) -> GenerationResult:
        params = self._build_params(request)

        try:
            if request.max_tokens > _STREAM_THRESHOLD:
                async with self._client.messages.stream(**params) as stream:
                    message = await stream.get_final_message()
            else:
                message = await self._client.messages.create(**params)
        except anthropic.APIStatusError as exc:
            raise self._translate_status_error(exc) from exc
        except anthropic.APIConnectionError as exc:
            raise LLMError(f"无法连接模型服务：{exc}", retryable=True) from exc

        self._log_cache_usage(message.usage, request)

        # A refusal arrives as HTTP 200 with an empty or partial content list,
        # so it must be detected before touching content. Callers turn this
        # into a user-facing message rather than a retry of the same prompt.
        if getattr(message, "stop_reason", None) == "refusal":
            details = getattr(message, "stop_details", None)
            category = getattr(details, "category", None) if details else None
            logger.warning("Model refused the request (category=%s)", category)
            return GenerationResult(
                data={},
                model=message.model,
                usage=_usage_dict(message.usage),
                refused=True,
            )

        data = self._extract_json(message)
        return GenerationResult(
            data=data,
            model=message.model,
            usage=_usage_dict(message.usage),
        )

    async def extract_text_from_image(
        self,
        image: bytes,
        *,
        media_type: str,
        instruction: str,
        model: str,
    ) -> str:
        encoded = base64.standard_b64encode(image).decode("ascii")
        try:
            message = await self._client.messages.create(
                model=model or self._default_model,
                max_tokens=8192,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "image",
                                "source": {
                                    "type": "base64",
                                    "media_type": media_type,
                                    "data": encoded,
                                },
                            },
                            {"type": "text", "text": instruction},
                        ],
                    }
                ],
            )
        except anthropic.APIStatusError as exc:
            raise self._translate_status_error(exc) from exc
        except anthropic.APIConnectionError as exc:
            raise LLMError(f"无法连接模型服务：{exc}", retryable=True) from exc

        if getattr(message, "stop_reason", None) == "refusal":
            raise LLMError("模型拒绝处理这张图片。", retryable=False)

        text = next(
            (block.text for block in message.content if getattr(block, "type", None) == "text"),
            "",
        ).strip()
        if not text:
            raise LLMError("没有从图片里识别到文字。", retryable=True)
        return text

    async def aclose(self) -> None:
        await self._client.close()

    # ------------------------------------------------------------------
    # Request construction
    # ------------------------------------------------------------------

    def _build_params(self, request: GenerationRequest) -> dict[str, Any]:
        # The cache breakpoint sits at the end of the stable block, so the
        # volatile per-call instruction that follows does not invalidate it.
        system_blocks: list[dict[str, Any]] = [
            {
                "type": "text",
                "text": request.system,
                "cache_control": {"type": "ephemeral"},
            }
        ]
        if request.task:
            system_blocks.append({"type": "text", "text": request.task})

        params: dict[str, Any] = {
            "model": request.model or self._default_model,
            "max_tokens": request.max_tokens,
            "system": system_blocks,
            "messages": [dict(message) for message in request.messages],
            "output_config": {
                "effort": request.effort,
                "format": {
                    "type": "json_schema",
                    "schema": dict(request.schema),
                },
            },
        }
        # temperature is deliberately never sent: Claude Opus 5 rejects
        # sampling parameters with a 400.
        return params

    @staticmethod
    def _extract_json(message: Any) -> dict[str, Any]:
        """Pull the schema-constrained JSON out of the response."""
        text = next(
            (block.text for block in message.content if getattr(block, "type", None) == "text"),
            None,
        )
        if not text:
            raise LLMError("模型返回了空内容。", retryable=True)
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError as exc:
            # Should not happen with structured outputs; surface it clearly
            # rather than returning half-parsed data.
            raise LLMError(f"模型返回的内容不是合法 JSON：{exc}", retryable=True) from exc
        if not isinstance(parsed, dict):
            raise LLMError("模型返回的 JSON 顶层不是对象。", retryable=True)
        return parsed

    @staticmethod
    def _translate_status_error(exc: anthropic.APIStatusError) -> LLMError:
        status = exc.status_code
        if status == 429:
            return LLMError("模型服务限流，请稍后重试。", retryable=True)
        if status >= 500:
            return LLMError(f"模型服务暂时不可用（{status}），请重试。", retryable=True)
        if status == 401:
            return LLMError("模型 API Key 无效，请检查 LLM_API_KEY。", retryable=False)
        if status == 404:
            return LLMError("模型不存在，请检查 LLM_MODEL 配置。", retryable=False)
        return LLMError(f"模型调用失败（{status}）：{exc.message}", retryable=False)

    @staticmethod
    def _log_cache_usage(usage: Any, request: GenerationRequest) -> None:
        """Cache hits are silent when they fail, so make them observable."""
        read = getattr(usage, "cache_read_input_tokens", 0) or 0
        written = getattr(usage, "cache_creation_input_tokens", 0) or 0
        logger.debug(
            "LLM call schema=%s cache_read=%s cache_write=%s",
            request.schema_name,
            read,
            written,
        )


def _usage_dict(usage: Any) -> dict[str, Any]:
    if usage is None:
        return {}
    return {
        "input_tokens": getattr(usage, "input_tokens", None),
        "output_tokens": getattr(usage, "output_tokens", None),
        "cache_read_input_tokens": getattr(usage, "cache_read_input_tokens", None),
        "cache_creation_input_tokens": getattr(usage, "cache_creation_input_tokens", None),
    }
