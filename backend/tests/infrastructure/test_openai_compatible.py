"""OpenAI-compatible provider tests.

These cover the parts that differ from the Anthropic path and were established
by probing the live DeepSeek endpoint: schema-in-prompt with local validation,
the effort mapping, and the request shape (two system blocks, no sampling
parameters).

No network calls.
"""

from __future__ import annotations

import logging

import pytest

from app.core.config import Settings
from app.modules.interviews.application.prompts import INTERVIEW_QUESTION_SCHEMA
from app.application.ports.llm import GenerationRequest, LLMError
from app.infrastructure.ai.factory import create_llm_provider
from app.infrastructure.ai.openai_compatible import (
    _EFFORT_MAP,
    OpenAICompatibleProvider,
    _parse_json,
    _usage,
    _validate,
)
from app.application.ports.schema_names import INTERVIEW_QUESTION_SCHEMA_NAME

VALID = {
    "question": "讲一个你优化过的接口。",
    "is_followup": False,
    "focus_jd_point": "熟悉 FastAPI",
    "focus_resume_point": "订单系统拆分",
    "rationale": "考察后端性能经验。",
}


def _settings(**overrides) -> Settings:
    return Settings(
        _env_file=None,
        llm_provider="deepseek",
        llm_api_key="test-key",
        **overrides,
    )


def _provider(**overrides) -> OpenAICompatibleProvider:
    settings = _settings(**overrides)
    return OpenAICompatibleProvider(settings, base_url=settings.llm_base_url, name="deepseek")


def _request(**overrides) -> GenerationRequest:
    payload = {
        "system": "STABLE PREFIX",
        "task": "VOLATILE TASK",
        "messages": [{"role": "user", "content": "hi"}],
        "schema": INTERVIEW_QUESTION_SCHEMA,
        "schema_name": INTERVIEW_QUESTION_SCHEMA_NAME,
        "model": "deepseek-flash",
    }
    payload.update(overrides)
    return GenerationRequest(**payload)


# ----------------------------------------------------------------------
# Provider defaults and wiring
# ----------------------------------------------------------------------


def test_deepseek_defaults_are_applied() -> None:
    """Switching LLM_PROVIDER alone should be enough to get a working setup."""
    settings = Settings(_env_file=None, llm_provider="deepseek", llm_api_key="k")
    assert settings.llm_model == "deepseek-flash"
    assert settings.llm_base_url == "https://api.deepseek.com/v1"


def test_explicit_values_win_over_defaults() -> None:
    settings = Settings(
        _env_file=None,
        llm_provider="deepseek",
        llm_api_key="k",
        llm_model="deepseek-v4-pro",
        llm_base_url="https://proxy.example/v1",
    )
    assert settings.llm_model == "deepseek-v4-pro"
    assert settings.llm_base_url == "https://proxy.example/v1"


def test_factory_builds_the_openai_compatible_provider() -> None:
    provider = create_llm_provider(_settings())
    assert provider.name == "deepseek"
    assert provider.supports_images is True


def test_openai_compatible_requires_a_base_url() -> None:
    with pytest.raises(ValueError, match="LLM_BASE_URL"):
        Settings(_env_file=None, llm_provider="openai_compatible", llm_api_key="k")


def test_echo_needs_no_key_and_reports_no_vision() -> None:
    provider = create_llm_provider(Settings(_env_file=None))
    assert provider.name == "echo"
    assert provider.supports_images is False


# ----------------------------------------------------------------------
# Request shape
# ----------------------------------------------------------------------


def test_messages_put_the_stable_prefix_first() -> None:
    """Automatic prefix caching only pays off if the long block leads."""
    messages = _provider()._build_messages(_request())
    assert messages[0] == {"role": "system", "content": "STABLE PREFIX"}
    assert messages[1]["role"] == "system"
    # The per-call wording sits after the stable block, never merged into it.
    assert "VOLATILE TASK" in messages[1]["content"]
    assert messages[2] == {"role": "user", "content": "hi"}


def test_instruction_carries_the_schema_because_the_api_cannot_enforce_it() -> None:
    """`json_schema` returns 400 here, so the schema must be in the prompt."""
    messages = _provider()._build_messages(_request())
    instruction = messages[1]["content"]
    assert "json" in instruction.lower()
    for field in INTERVIEW_QUESTION_SCHEMA["required"]:
        assert field in instruction


def test_request_omits_sampling_parameters() -> None:
    messages = _provider()._build_messages(_request())
    assert all("temperature" not in str(m) for m in messages)


@pytest.mark.parametrize(
    ("effort", "expected"),
    [("low", "low"), ("medium", "low"), ("high", "high"), ("xhigh", "max"), ("max", "max")],
)
def test_effort_maps_onto_the_levels_this_api_exposes(effort: str, expected: str) -> None:
    """DeepSeek accepts only low/high/max; unknown values must not leak through."""
    assert _EFFORT_MAP[effort] == expected
    assert _EFFORT_MAP[effort] in {"low", "high", "max"}


# ----------------------------------------------------------------------
# Response handling
# ----------------------------------------------------------------------


@pytest.mark.parametrize(
    "raw",
    [
        '{"a": 1}',
        '```json\n{"a": 1}\n```',
        '```\n{"a": 1}\n```',
        '  {"a": 1}  ',
    ],
)
def test_parses_plain_and_fenced_json(raw: str) -> None:
    assert _parse_json(raw) == {"a": 1}


@pytest.mark.parametrize("raw", ["not json", "", "[1,2,3]", '{"a": '])
def test_rejects_unusable_content(raw: str) -> None:
    with pytest.raises(LLMError):
        _parse_json(raw)


def test_valid_payload_passes() -> None:
    _validate(VALID, INTERVIEW_QUESTION_SCHEMA, INTERVIEW_QUESTION_SCHEMA_NAME)


def test_missing_required_field_is_caught_early() -> None:
    """Otherwise this surfaces much later as a KeyError deep in a service."""
    broken = {k: v for k, v in VALID.items() if k != "question"}
    with pytest.raises(LLMError, match="question"):
        _validate(broken, INTERVIEW_QUESTION_SCHEMA, INTERVIEW_QUESTION_SCHEMA_NAME)


def test_wrong_type_is_caught() -> None:
    with pytest.raises(LLMError):
        _validate({**VALID, "is_followup": "false"}, INTERVIEW_QUESTION_SCHEMA, "q")


def test_integer_fields_reject_booleans() -> None:
    """bool is a subclass of int in Python, so this needs an explicit check."""
    schema = {"type": "object", "properties": {"n": {"type": "integer"}}, "required": ["n"]}
    with pytest.raises(LLMError):
        _validate({"n": True}, schema, "s")
    _validate({"n": 3}, schema, "s")


def test_nested_array_items_are_validated() -> None:
    schema = {
        "type": "object",
        "properties": {
            "rows": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {"source": {"type": "string", "enum": ["resume", "answer"]}},
                    "required": ["source"],
                },
            }
        },
        "required": ["rows"],
    }
    _validate({"rows": [{"source": "resume"}]}, schema, "s")
    with pytest.raises(LLMError, match="取值不在允许范围内"):
        _validate({"rows": [{"source": "made_up"}]}, schema, "s")
    with pytest.raises(LLMError):
        _validate({"rows": [{"nope": 1}]}, schema, "s")


def test_usage_maps_cache_and_reasoning_fields() -> None:
    """Cache-hit logging must work the same way as on the Anthropic path."""
    mapped = _usage(
        {
            "prompt_tokens": 100,
            "completion_tokens": 40,
            "prompt_cache_hit_tokens": 80,
            "completion_tokens_details": {"reasoning_tokens": 25},
        }
    )
    assert mapped["input_tokens"] == 100
    assert mapped["output_tokens"] == 40
    assert mapped["cache_read_input_tokens"] == 80
    assert mapped["reasoning_tokens"] == 25


def test_usage_tolerates_a_missing_block() -> None:
    assert _usage(None) == {}


def test_error_translation_flags_what_is_worth_retrying() -> None:
    assert _provider()._translate(401, "bad key").retryable is False
    assert _provider()._translate(402, "no balance").retryable is False
    assert _provider()._translate(404, "no model").retryable is False
    assert _provider()._translate(400, "bad request").retryable is False
    # 503 "service is too busy" is the observed transient case.
    assert _provider()._translate(503, "too busy").retryable is True


async def test_a_length_finish_is_explained_rather_than_retried() -> None:
    """Truncation by reasoning is a config problem, so retrying would not help."""
    provider = _provider()

    async def fake_post(path, payload, **kwargs):  # noqa: ANN001
        return {
            "model": "deepseek-flash",
            "choices": [{"message": {"content": ""}, "finish_reason": "length"}],
        }

    provider._post = fake_post  # type: ignore[method-assign]
    with pytest.raises(LLMError) as excinfo:
        await provider.generate_structured(_request())
    assert excinfo.value.retryable is False
    assert "max_tokens" in str(excinfo.value)


# ----------------------------------------------------------------------
# Swallowed requests, retry budgets, and log hygiene
# ----------------------------------------------------------------------
#
# DeepSeek answers roughly half of all requests during a degraded period with
# nothing at all — no status, no headers, no body. These cover the behaviour
# that makes that survivable, and the logging that makes it visible next time.


class _FakeResponse:
    def __init__(self, status_code: int, payload: dict | None = None, text: str = "") -> None:
        self.status_code = status_code
        self._payload = payload or {}
        self.text = text

    def json(self) -> dict:
        return self._payload


def _ok_body() -> dict:
    import json as _json

    return {
        "model": "deepseek-flash",
        "choices": [{"message": {"content": _json.dumps(VALID)}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5},
    }


def _no_backoff() -> object:
    """Stub the sleep so retry tests do not actually wait."""

    async def _noop(*args: object, **kwargs: object) -> None:
        return None

    return _noop


async def test_swallowed_requests_are_retried_until_one_lands() -> None:
    """The core fix: a request that is never answered must not end the turn."""
    provider = _provider()
    provider._backoff = _no_backoff()  # type: ignore[method-assign]
    seen = {"n": 0}

    async def fake_post(url, **kwargs):  # noqa: ANN001
        seen["n"] += 1
        if seen["n"] <= 2:
            raise TimeoutError("swallowed: no response at all")
        return _FakeResponse(200, _ok_body())

    provider._client.post = fake_post  # type: ignore[method-assign]

    result = await provider.generate_structured(
        _request(timeout_seconds=0.01, max_attempts=5)
    )

    assert seen["n"] == 3, "should have retried past the two swallowed attempts"
    assert result.data["question"] == VALID["question"]


async def test_the_attempt_budget_is_honoured_and_the_error_is_retryable() -> None:
    provider = _provider()
    provider._backoff = _no_backoff()  # type: ignore[method-assign]
    seen = {"n": 0}

    async def always_swallowed(url, **kwargs):  # noqa: ANN001
        seen["n"] += 1
        raise TimeoutError("swallowed")

    provider._client.post = always_swallowed  # type: ignore[method-assign]

    with pytest.raises(LLMError) as excinfo:
        await provider.generate_structured(_request(timeout_seconds=0.01, max_attempts=3))

    assert seen["n"] == 3, "exactly the budget, not more"
    # The frontend offers a retry button on this, so it must be flagged.
    assert excinfo.value.retryable is True


async def test_a_larger_attempt_budget_buys_a_higher_success_rate() -> None:
    """With ~50% of requests swallowed, attempts are the only real lever."""
    provider = _provider()
    provider._backoff = _no_backoff()  # type: ignore[method-assign]
    seen = {"n": 0}

    async def swallow_four(url, **kwargs):  # noqa: ANN001
        seen["n"] += 1
        if seen["n"] <= 4:
            raise TimeoutError("swallowed")
        return _FakeResponse(200, _ok_body())

    provider._client.post = swallow_four  # type: ignore[method-assign]

    # Two attempts (the old default) would have failed here; five survives.
    result = await provider.generate_structured(
        _request(timeout_seconds=0.01, max_attempts=5)
    )
    assert seen["n"] == 5
    assert result.data["question"] == VALID["question"]


async def test_logs_carry_timing_and_tokens_but_no_user_content(caplog) -> None:
    """The stalls were invisible before because only retries were logged."""
    provider = _provider()
    secret = "某公司的机密岗位描述与张三的简历原文"

    async def fake_post(url, **kwargs):  # noqa: ANN001
        return _FakeResponse(200, _ok_body())

    provider._client.post = fake_post  # type: ignore[method-assign]

    with caplog.at_level(logging.INFO):
        await provider.generate_structured(
            _request(system=secret, messages=[{"role": "user", "content": secret}])
        )

    text = caplog.text
    assert "llm call" in text
    assert "outcome=ok" in text
    assert "attempts=" in text
    assert "elapsed=" in text
    assert "input_tokens=" in text
    # The whole point: diagnosable without recording the user's material.
    assert secret not in text


async def test_a_timeout_outcome_is_logged_before_raising(caplog) -> None:
    provider = _provider()
    provider._backoff = _no_backoff()  # type: ignore[method-assign]

    async def always_swallowed(url, **kwargs):  # noqa: ANN001
        raise TimeoutError("swallowed")

    provider._client.post = always_swallowed  # type: ignore[method-assign]

    with caplog.at_level(logging.INFO):
        with pytest.raises(LLMError):
            await provider.generate_structured(_request(timeout_seconds=0.01, max_attempts=2))

    assert "outcome=timeout" in caplog.text
