"""LangChain adapter for structured text generation.

The interview application depends only on ``LLMProvider``. This adapter owns
the runnable and the retry policy, so a future LangGraph node can invoke the
same provider without moving interview state or HTTP concerns into the graph.
Image extraction remains in the existing vision adapter.
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any, Callable

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.runnables import Runnable
from openai import APIConnectionError, APIStatusError, APITimeoutError

from app.core.config import Settings
from app.application.ports.llm import GenerationRequest, GenerationResult, LLMError
from app.infrastructure.ai.openai_compatible import (
    OpenAICompatibleProvider,
    _EFFORT_MAP,
    _parse_json,
    _validate,
)
from app.infrastructure.ai.capabilities import model_supports_images
from app.application.ports.schema_names import INTERVIEW_QUESTION_SCHEMA_NAME, MATERIAL_MATCH_SCHEMA_NAME

logger = logging.getLogger(__name__)


class LangChainProvider:
    """Text via LangChain, image OCR via the existing compatible endpoint."""

    @property
    def supports_images(self) -> bool:
        """Whether the configured model accepts image input.

        Derived, not assumed. This was hardcoded ``True``, which meant picking a
        text-only model still advertised image support through ``/health`` — so
        the JD field offered "paste a screenshot", accepted the paste, and only
        then failed. A manual override exists for models the capability table
        does not know about.
        """
        override = self._settings.llm_supports_images
        if override is not None:
            return override
        return model_supports_images(self._settings.llm_provider, self._settings.llm_model)

    def __init__(
        self,
        settings: Settings,
        *,
        model_factory: Callable[[GenerationRequest], Runnable] | None = None,
    ) -> None:
        self.name = settings.llm_provider
        self._settings = settings
        self._model_factory = model_factory or self._build_model
        self._question_cooldown_until = 0.0
        self._vision = OpenAICompatibleProvider(
            settings, base_url=settings.llm_base_url, name=settings.llm_provider
        )

    def _build_model(self, request: GenerationRequest) -> Runnable:
        common: dict[str, Any] = {
            "model": request.model or self._settings.llm_model,
            "api_key": self._settings.llm_api_key,
            "base_url": self._settings.llm_base_url,
            # Retries are explicit below; SDK retries would bypass our budget.
            "max_retries": 0,
            "timeout": request.timeout_seconds or self._settings.llm_request_timeout_seconds,
        }
        if self.name == "deepseek":
            from langchain_deepseek import ChatDeepSeek

            model = ChatDeepSeek(**common)
        else:
            from langchain_openai import ChatOpenAI

            model = ChatOpenAI(**common)
        # DeepSeek supports json_object, not json_schema. Keep local validation.
        kwargs: dict[str, Any] = {
            "response_format": {"type": "json_object"},
            "max_tokens": request.max_tokens,
        }
        if self.name == "deepseek":
            if request.schema_name in {INTERVIEW_QUESTION_SCHEMA_NAME, MATERIAL_MATCH_SCHEMA_NAME}:
                # Interview questions need speed more than hidden reasoning.
                # DeepSeek enables thinking by default even at low effort.
                kwargs["extra_body"] = {"thinking": {"type": "disabled"}}
            else:
                kwargs["reasoning_effort"] = _EFFORT_MAP.get(
                    request.effort, self._settings.llm_default_effort
                )
        if request.temperature is not None:
            kwargs["temperature"] = request.temperature
        return model.bind(**kwargs)

    @staticmethod
    def _messages(request: GenerationRequest) -> list[Any]:
        instruction = OpenAICompatibleProvider._instruction(request)
        messages: list[Any] = [SystemMessage(content=request.system)]
        if instruction:
            messages.append(SystemMessage(content=instruction))
        for item in request.messages:
            role = item.get("role", "user")
            content = item.get("content", "")
            if role == "assistant":
                messages.append(AIMessage(content=content))
            elif role == "system":
                messages.append(SystemMessage(content=content))
            else:
                messages.append(HumanMessage(content=content))
        return messages

    async def generate_structured(self, request: GenerationRequest) -> GenerationResult:
        is_deepseek_question = (
            self.name == "deepseek"
            and request.schema_name == INTERVIEW_QUESTION_SCHEMA_NAME
        )
        if is_deepseek_question and time.monotonic() < self._question_cooldown_until:
            raise LLMError("DeepSeek 暂时拥堵，使用备用问题。", retryable=True)
        runnable = self._model_factory(request)
        messages = self._messages(request)
        attempts = max(1, request.max_attempts or self._settings.llm_max_attempts)
        timeout = request.timeout_seconds or self._settings.llm_request_timeout_seconds
        started = time.monotonic()
        last_error: LLMError | None = None
        upstream_unresponsive = False

        for attempt in range(1, attempts + 1):
            try:
                response = await asyncio.wait_for(runnable.ainvoke(messages), timeout=timeout)
                content = response.content
                if not isinstance(content, str) or not content.strip():
                    finish = response.response_metadata.get("finish_reason")
                    raise LLMError(
                        "模型输出被截断，请增大输出预算。" if finish == "length" else "模型没有返回内容。",
                        retryable=finish != "length",
                    )
                parsed = _parse_json(content)
                _validate(parsed, request.schema, request.schema_name)
                if "question" in request.schema.get("required", []) and not str(
                    parsed.get("question", "")
                ).strip():
                    raise LLMError("模型返回了空问题。", retryable=True)
                usage = dict(response.usage_metadata or {})
                logger.info(
                    "llm call label=%s outcome=ok attempts=%d elapsed=%.1fs model=%s input_tokens=%s output_tokens=%s",
                    request.schema_name, attempt, time.monotonic() - started,
                    response.response_metadata.get("model_name", request.model),
                    usage.get("input_tokens"), usage.get("output_tokens"),
                )
                if is_deepseek_question:
                    self._question_cooldown_until = 0.0
                return GenerationResult(
                    data=parsed,
                    model=str(response.response_metadata.get("model_name") or request.model),
                    usage=usage,
                )
            except asyncio.CancelledError:
                raise
            except (TimeoutError, APITimeoutError, APIConnectionError) as exc:
                upstream_unresponsive = True
                last_error = LLMError("模型服务响应超时或连接中断，请重试。", retryable=True)
                logger.warning("llm call label=%s attempt=%d timeout_or_connection=%s", request.schema_name, attempt, type(exc).__name__)
            except APIStatusError as exc:
                retryable = exc.status_code in {408, 409, 429, 500, 502, 503, 504}
                upstream_unresponsive = upstream_unresponsive or retryable
                last_error = LLMError(f"模型服务返回 HTTP {exc.status_code}。", retryable=retryable)
                logger.warning("llm call label=%s attempt=%d status=%d", request.schema_name, attempt, exc.status_code)
            except LLMError as exc:
                last_error = exc
                logger.warning("llm call label=%s attempt=%d invalid_output=%s", request.schema_name, attempt, type(exc).__name__)
            except Exception as exc:
                logger.exception("llm call label=%s attempt=%d unexpected_error", request.schema_name, attempt)
                raise LLMError("模型调用发生异常，请检查后端日志。", retryable=False) from exc
            if last_error is not None and not last_error.retryable:
                break
            if attempt < attempts:
                await asyncio.sleep(min(0.5 * attempt, 2.0))

        logger.error(
            "llm call label=%s outcome=failed attempts=%d elapsed=%.1fs",
            request.schema_name, attempt, time.monotonic() - started,
        )
        if is_deepseek_question and upstream_unresponsive:
            self._question_cooldown_until = (
                time.monotonic() + self._settings.llm_question_cooldown_seconds
            )
        raise last_error or LLMError("模型服务不可用，请重试。")

    async def extract_text_from_image(
        self, image: bytes, *, media_type: str, instruction: str, model: str
    ) -> str:
        return await self._vision.extract_text_from_image(
            image, media_type=media_type, instruction=instruction, model=model
        )

    async def aclose(self) -> None:
        await self._vision.aclose()
