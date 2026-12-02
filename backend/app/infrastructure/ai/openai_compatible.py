"""Provider for any OpenAI-compatible chat completions endpoint.

Written for DeepSeek, but nothing here is DeepSeek-specific except the default
base URL — pointing ``LLM_BASE_URL`` at another compatible gateway is a config
change.

Three behaviours of this class of API drive the implementation, and each one
was verified against the live DeepSeek endpoint rather than assumed:

1. **``response_format: json_schema`` is NOT available** (returns HTTP 400).
   Only ``json_object`` works, which guarantees syntactically valid JSON but
   *not* conformance to a schema. So the schema is written into the prompt and
   the response is validated locally — see :func:`_validate`.
2. **Reasoning tokens count against `max_tokens`.** With the default
   ``reasoning_effort`` of ``high``, a tight budget is consumed entirely by
   reasoning and ``content`` comes back empty. Hence the explicit effort
   mapping below and the generous budgets in ``prompts.py``, plus a
   ``finish_reason == "length"`` check that turns that failure into a clear
   error instead of an empty question.
3. **The service returns 503 "too busy" under load.** That is transient and
   worth retrying in-process; surfacing it immediately would make the
   interview feel broken.

Prompt caching on these endpoints is automatic and prefix-based, so the stable
system text (persona + JD + resume) is emitted first and the per-call
instruction second — the same ordering the Anthropic provider uses, for the
same reason.
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import random
import time
from typing import Any, Iterable, Mapping, Sequence

import httpx

from app.core.config import Settings
from app.application.ports.llm import (
    Effort,
    GenerationRequest,
    GenerationResult,
    LLMError,
)

__all__ = ["OpenAICompatibleProvider"]

logger = logging.getLogger(__name__)

#: DeepSeek exposes only low / high / max. `medium` maps down to `low` because
#: question generation sits inside the interview loop, where a long reasoning
#: pause between answers is felt directly by the user. Raise it to "high" in
#: one place below if question quality matters more than responsiveness.
_EFFORT_MAP: dict[str, str] = {
    "low": "low",
    "medium": "low",
    "high": "high",
    "xhigh": "max",
    "max": "max",
}

#: Transient statuses worth retrying in-process.
_RETRY_STATUSES = frozenset({408, 409, 429, 500, 502, 503, 504})

#: Extra attempts granted to *fast* failures (a status code comes back in
#: milliseconds, measured ~0.1s for a 503) on top of the timeout budget.
#:
#: The two failure modes cost wildly different amounts of the user's time — a
#: 503 costs ~0.1s to retry, a stall costs the full timeout — and this endpoint
#: does both, with 503s observed on roughly 1 call in 4. Uniform retry counts
#: would either over-wait on stalls or under-retry the cheap ones.
_FAST_RETRY_BONUS = 4


class OpenAICompatibleProvider:
    name = "openai_compatible"
    supports_images = True

    def __init__(
        self,
        settings: Settings,
        *,
        base_url: str,
        name: str | None = None,
    ) -> None:
        self._model = settings.llm_model
        self._default_effort = settings.llm_default_effort
        self._max_attempts = max(1, settings.llm_max_attempts)
        self._timeout = settings.llm_request_timeout_seconds
        self._base_url = base_url.rstrip("/")
        if name:
            self.name = name
        self._client = httpx.AsyncClient(
            base_url=self._base_url,
            headers={
                "Authorization": f"Bearer {settings.llm_api_key}",
                "Content-Type": "application/json",
            },
            # Connect quickly and fail fast on a dead endpoint, but allow the
            # full read window — reasoning models legitimately send nothing
            # until their reasoning finishes.
            timeout=httpx.Timeout(
                settings.llm_request_timeout_seconds,
                connect=10.0,
            ),
        )

    # ------------------------------------------------------------------
    # Structured generation
    # ------------------------------------------------------------------

    async def generate_structured(self, request: GenerationRequest) -> GenerationResult:
        payload: dict[str, Any] = {
            "model": request.model or self._model,
            "messages": self._build_messages(request),
            "response_format": {"type": "json_object"},
            "reasoning_effort": _EFFORT_MAP.get(request.effort, self._default_effort),
            "max_tokens": request.max_tokens,
        }

        data = await self._post(
            "/chat/completions",
            payload,
            timeout=request.timeout_seconds or self._timeout,
            max_attempts=request.max_attempts or self._max_attempts,
            label=request.schema_name,
        )
        choice = _first_choice(data)
        content = (choice.get("message") or {}).get("content") or ""

        if not content.strip():
            raise LLMError(
                "模型没有返回内容"
                + (
                    "（推理消耗了全部输出预算，请调高 max_tokens）"
                    if choice.get("finish_reason") == "length"
                    else ""
                ),
                retryable=choice.get("finish_reason") != "length",
            )

        parsed = _parse_json(content)
        _validate(parsed, request.schema, request.schema_name)

        return GenerationResult(
            data=parsed,
            model=str(data.get("model") or request.model),
            usage=_usage(data.get("usage")),
        )

    # ------------------------------------------------------------------
    # Vision: read text out of an image once, up front
    # ------------------------------------------------------------------

    async def extract_text_from_image(
        self,
        image: bytes,
        *,
        media_type: str,
        instruction: str,
        model: str,
    ) -> str:
        encoded = base64.b64encode(image).decode("ascii")
        payload: dict[str, Any] = {
            "model": model or self._model,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": instruction},
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:{media_type};base64,{encoded}"},
                        },
                    ],
                }
            ],
            # Transcription is a perception task, not a reasoning one.
            "reasoning_effort": "low",
            "max_tokens": 8192,
        }
        data = await self._post(
            "/chat/completions",
            payload,
            timeout=max(self._timeout, 60.0),
            max_attempts=self._max_attempts,
            label="image_text",
        )
        text = ((_first_choice(data).get("message") or {}).get("content") or "").strip()
        if not text:
            raise LLMError("没有从图片里识别到文字。", retryable=True)
        return text

    async def aclose(self) -> None:
        await self._client.aclose()

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------

    def _build_messages(self, request: GenerationRequest) -> list[dict[str, Any]]:
        """Stable system block first, per-call instruction second.

        Keeping the long JD+resume block ahead of the per-call text is what
        lets the endpoint's automatic prefix cache actually hit.
        """
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": request.system}
        ]
        instruction = self._instruction(request)
        if instruction:
            messages.append({"role": "system", "content": instruction})
        for message in request.messages:
            messages.append(
                {"role": str(message.get("role", "user")), "content": str(message.get("content", ""))}
            )
        return messages

    @staticmethod
    def _instruction(request: GenerationRequest) -> str:
        """Task wording plus the schema, since the API cannot enforce it."""
        parts: list[str] = []
        if request.task:
            parts.append(request.task)
        parts.append(
            "只输出一个 JSON 对象，不要输出任何解释、Markdown 代码块或多余文字。\n"
            "必须严格符合下面的 JSON Schema：\n"
            f"{json.dumps(request.schema, ensure_ascii=False)}"
        )
        return "\n\n".join(parts)

    async def _post(
        self,
        path: str,
        payload: Mapping[str, Any],
        *,
        timeout: float,
        max_attempts: int,
        label: str = "call",
    ) -> dict[str, Any]:
        """POST with retries, bounded per attempt and in total.

        Two failure modes with very different costs, measured against the live
        endpoint:

        * **A swallowed request.** DeepSeek answers some requests with nothing
          at all — no headers, no status, no body — and simply holds the
          connection. Roughly one in two during a degraded period, and the
          service's own 503 text says "we advise users to temporarily switch
          to alternative LLM API service providers". The only bound on this is
          `timeout`, so it is the dominant term in user-visible latency.
        * **A fast rejection** (503/429), which answers in ~0.1s.

        Hence separate budgets: attempts are the lever that converts a flaky
        upstream into a working one (at a 50% swallow rate, 2 attempts leaves a
        25% failure rate and 5 leaves ~3%), while `timeout` is what each
        swallowed attempt costs. Those two numbers trade against each other,
        which is why callers pass both — an interactive question can afford
        five 25s attempts, a one-off report prefers fewer, longer ones.
        """
        slow_budget = max_attempts
        fast_budget = max_attempts + _FAST_RETRY_BONUS
        attempt = 0
        call_started = time.monotonic()

        while slow_budget > 0 or fast_budget > 0:
            attempt += 1
            try:
                # The wall-clock ceiling, and it has to be wait_for rather than
                # the client's own timeout. httpx's read timeout is *per chunk*
                # and resets on every byte received, so a response that
                # trickles data holds the connection open indefinitely —
                # verified: a call sat for 240s+ with a 75s timeout configured
                # and never tripped it.
                response = await asyncio.wait_for(
                    self._client.post(path, json=dict(payload)),
                    timeout=timeout,
                )
            except (TimeoutError, httpx.TimeoutException) as exc:
                slow_budget -= 1
                if slow_budget <= 0:
                    self._log_call(label, attempt, call_started, "timeout", timeout=timeout)
                    raise LLMError(
                        f"模型服务连续 {attempt} 次没有响应（每次等待 {timeout:.0f} 秒）。"
                        "该服务当前可能过载，请稍后重试。",
                        retryable=True,
                    ) from exc
                await self._backoff(attempt, f"no response within {timeout:.0f}s")
                continue
            except httpx.HTTPError as exc:
                slow_budget -= 1
                if slow_budget <= 0:
                    self._log_call(label, attempt, call_started, "connection_error")
                    raise LLMError(f"无法连接模型服务：{exc}", retryable=True) from exc
                await self._backoff(attempt, f"connection error: {exc}")
                continue

            if response.status_code == 200:
                try:
                    body = response.json()
                except ValueError as exc:
                    self._log_call(label, attempt, call_started, "bad_json")
                    raise LLMError("模型服务返回了无法解析的内容。", retryable=True) from exc
                self._log_call(label, attempt, call_started, "ok", body=body)
                return body

            detail = response.text[:300]
            if response.status_code in _RETRY_STATUSES:
                fast_budget -= 1
                if fast_budget <= 0:
                    self._log_call(
                        label, attempt, call_started, "upstream_error",
                        status=response.status_code,
                    )
                    raise self._translate(response.status_code, detail)
                await self._backoff(attempt, f"HTTP {response.status_code}: {detail}", fast=True)
                continue

            # 4xx other than 429 will fail identically on a retry.
            self._log_call(
                label, attempt, call_started, "rejected", status=response.status_code
            )
            raise self._translate(response.status_code, detail)

        raise LLMError("模型服务持续不可用，请稍后重试。", retryable=True)

    @staticmethod
    def _log_call(
        label: str,
        attempts: int,
        started: float,
        outcome: str,
        *,
        status: int | None = None,
        timeout: float | None = None,
        body: Mapping[str, Any] | None = None,
    ) -> None:
        """One line per upstream call: timing, attempts and token usage.

        Previously only retries were logged, so a call that succeeded slowly —
        or one that took four attempts — left no trace and the 151s stalls were
        invisible until they became a 502. Deliberately records no prompt or
        response text: those contain the user's JD, resume and answers.
        """
        parts = [
            f"llm call label={label}",
            f"outcome={outcome}",
            f"attempts={attempts}",
            f"elapsed={time.monotonic() - started:.1f}s",
        ]
        if status is not None:
            parts.append(f"status={status}")
        if timeout is not None:
            parts.append(f"per_attempt_timeout={timeout:.0f}s")
        if body is not None:
            parts.append(f"model={body.get('model')}")
            usage = _usage(body.get("usage"))
            for key in ("input_tokens", "output_tokens", "reasoning_tokens", "cache_read_input_tokens"):
                value = usage.get(key)
                if value is not None:
                    parts.append(f"{key}={value}")
        logger.info(" ".join(parts))

    async def _backoff(self, attempt: int, reason: str, *, fast: bool = False) -> None:
        # Fast failures get a short wait; stalls back off so a struggling
        # service is not hammered. Jittered either way so a burst of interview
        # requests does not retry in lockstep.
        base = 0.4 if fast else min(8.0, 1.5**attempt)
        delay = base + random.uniform(0, 0.4)
        logger.warning("Retrying model call in %.1fs (%s)", delay, reason)
        await asyncio.sleep(delay)

    @staticmethod
    def _translate(status: int, detail: str) -> LLMError:
        if status == 401:
            return LLMError("模型 API Key 无效，请检查 LLM_API_KEY。", retryable=False)
        if status == 402:
            return LLMError("模型账户余额不足。", retryable=False)
        if status == 404:
            return LLMError("模型不存在，请检查 LLM_MODEL 配置。", retryable=False)
        if status == 400:
            return LLMError(f"模型拒绝了请求（400）：{detail}", retryable=False)
        return LLMError(f"模型调用失败（HTTP {status}）：{detail}", retryable=True)


# ----------------------------------------------------------------------
# Payload helpers
# ----------------------------------------------------------------------


def _first_choice(data: Mapping[str, Any]) -> dict[str, Any]:
    choices = data.get("choices")
    if not isinstance(choices, list) or not choices:
        raise LLMError("模型服务没有返回任何结果。", retryable=True)
    choice = choices[0]
    if not isinstance(choice, dict):
        raise LLMError("模型服务返回了意外的结果结构。", retryable=True)
    return choice


def _parse_json(content: str) -> dict[str, Any]:
    text = content.strip()
    # Some gateways wrap JSON in a fenced block despite response_format.
    if text.startswith("```"):
        text = text.split("```")[1] if "```" in text[3:] else text[3:]
        if text.lstrip().startswith("json"):
            text = text.lstrip()[4:]
        text = text.strip()
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError as exc:
        raise LLMError(f"模型返回的内容不是合法 JSON：{exc}", retryable=True) from exc
    if not isinstance(parsed, dict):
        raise LLMError("模型返回的 JSON 顶层不是对象。", retryable=True)
    return parsed


def _usage(usage: Any) -> dict[str, Any]:
    if not isinstance(usage, Mapping):
        return {}
    details = usage.get("completion_tokens_details") or {}
    return {
        "input_tokens": usage.get("prompt_tokens"),
        "output_tokens": usage.get("completion_tokens"),
        # Maps onto the same key the Anthropic provider reports, so cache-hit
        # logging works the same way for both.
        "cache_read_input_tokens": usage.get("prompt_cache_hit_tokens"),
        "reasoning_tokens": details.get("reasoning_tokens") if isinstance(details, Mapping) else None,
    }


# ----------------------------------------------------------------------
# Local schema validation
# ----------------------------------------------------------------------

_JSON_TYPES: dict[str, tuple[type, ...]] = {
    "string": (str,),
    "boolean": (bool,),
    "integer": (int,),
    "number": (int, float),
    "array": (list,),
    "object": (dict,),
}


def _validate(data: dict[str, Any], schema: Mapping[str, Any], schema_name: str) -> None:
    """Check the response actually matches the schema we asked for.

    ``json_object`` only promises valid JSON, so without this a model that
    drops a field would surface much later as a confusing ``KeyError`` deep in
    a service. Failures are retryable — resampling usually fixes them.
    """
    problems = list(_check(data, schema, "$"))
    if problems:
        raise LLMError(
            f"模型返回的 {schema_name} 不符合 schema：{'；'.join(problems[:3])}",
            retryable=True,
        )


def _check(value: Any, schema: Mapping[str, Any], path: str) -> Iterable[str]:
    expected = schema.get("type")
    if isinstance(expected, str):
        allowed = _JSON_TYPES.get(expected)
        if allowed is not None:
            # bool is a subclass of int, so an integer field must reject it.
            if expected in ("integer", "number") and isinstance(value, bool):
                yield f"{path} 应为 {expected}"
                return
            if not isinstance(value, allowed):
                yield f"{path} 应为 {expected}"
                return

    if "enum" in schema and value not in schema["enum"]:
        yield f"{path} 取值不在允许范围内"

    if isinstance(value, dict):
        for key in schema.get("required", []):
            if key not in value:
                yield f"{path}.{key} 缺失"
        properties = schema.get("properties") or {}
        for key, sub in properties.items():
            if key in value and isinstance(sub, Mapping):
                yield from _check(value[key], sub, f"{path}.{key}")

    if isinstance(value, list):
        items = schema.get("items")
        if isinstance(items, Mapping):
            for index, entry in enumerate(value):
                yield from _check(entry, items, f"{path}[{index}]")
