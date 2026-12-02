"""LLM layer tests: request shape, cache placement, and schema portability.

No network calls — these assert the request *we build*, which is where the
expensive mistakes live (a rejected schema, a cache breakpoint in the wrong
place, a sampling parameter that 400s).
"""

from __future__ import annotations

import pytest

from app.core.config import Settings
from app.modules.interviews.application.material_matching import MATERIAL_MATCH_SCHEMA
from app.modules.interviews.domain.entities.interview import EndMode, InterviewSession
from app.modules.interviews.application.prompts import (
    INTERVIEW_QUESTION_SCHEMA,
    INTERVIEW_REPORT_SCHEMA,
    build_question_request,
    build_report_request,
    build_system_prompt,
)
from app.infrastructure.ai.anthropic_provider import AnthropicProvider
from app.application.ports.llm import GenerationRequest
from app.infrastructure.ai.echo_provider import EchoProvider
from app.infrastructure.ai.factory import create_llm_provider
from app.infrastructure.ai.openai_compatible import (
    _parse_json,
    _validate,
    OpenAICompatibleProvider,
)
from app.application.ports.schema_names import (
    INTERVIEW_QUESTION_SCHEMA_NAME,
    INTERVIEW_REPORT_SCHEMA_NAME,
)

JD = "要求 3 年 Python 后端经验，熟悉 FastAPI。"
RESUME = "5 年后端经验，做过订单系统拆分。"

ALL_SCHEMAS = [INTERVIEW_QUESTION_SCHEMA, INTERVIEW_REPORT_SCHEMA, MATERIAL_MATCH_SCHEMA]

#: Claude's structured outputs reject these outright, and echo relies on the
#: same subset, so a violation here is a real 400 in production.
UNSUPPORTED_KEYWORDS = {
    "minLength",
    "maxLength",
    "minimum",
    "maximum",
    "exclusiveMinimum",
    "exclusiveMaximum",
    "multipleOf",
    "minItems",
    "maxItems",
    "uniqueItems",
    "pattern",
    "minProperties",
    "maxProperties",
    "recursiveRef",
}


def _walk(node, path: str = "$") -> None:
    if isinstance(node, dict):
        for key, value in node.items():
            assert key not in UNSUPPORTED_KEYWORDS, f"{path}.{key} is not supported by the API"
            if key == "type" and value == "object":
                assert node.get("additionalProperties") is False, f"{path} must set additionalProperties=false"
                assert "required" in node, f"{path} must declare required"
            _walk(value, f"{path}.{key}")
    elif isinstance(node, list):
        for index, value in enumerate(node):
            _walk(value, f"{path}[{index}]")


@pytest.mark.parametrize("schema", ALL_SCHEMAS)
def test_schemas_stay_inside_the_portable_subset(schema: dict) -> None:
    _walk(schema)


def test_schema_names_match_the_echo_registry() -> None:
    """Drift here would silently break offline mode."""
    provider = EchoProvider()
    for name in (INTERVIEW_QUESTION_SCHEMA_NAME, INTERVIEW_REPORT_SCHEMA_NAME):
        assert name in provider._handlers


def _session(**overrides) -> InterviewSession:
    payload = {
        "jd_text": JD,
        "resume_text": RESUME,
        "mode": EndMode.BY_QUESTION_COUNT,
        "question_limit": 3,
    }
    payload.update(overrides)
    return InterviewSession(**payload)


def test_system_prompt_is_identical_across_call_types() -> None:
    """One cached prefix per session, not one per call type."""
    session = _session()
    systems = {
        build_question_request(session, model="m").system,
        build_report_request(session, model="m").system,
    }
    assert len(systems) == 1


def test_the_volatile_instruction_lives_outside_the_system_prompt() -> None:
    session = _session()
    request = build_question_request(session, model="m")
    assert request.system == build_system_prompt(jd_text=JD, resume_text=RESUME)
    assert request.task and request.task not in request.system


def test_effort_is_tuned_per_call_site() -> None:
    """Interactive question generation stays cheap; the report goes deep."""
    session = _session()
    assert build_question_request(session, model="m").effort == "medium"
    assert build_report_request(session, model="m").effort == "high"


def _provider() -> AnthropicProvider:
    return AnthropicProvider(
        Settings(_env_file=None, llm_provider="anthropic", llm_api_key="test-key")
    )


def test_cache_breakpoint_sits_at_the_end_of_the_stable_block() -> None:
    request = GenerationRequest(
        system="STABLE",
        task="VOLATILE",
        messages=[{"role": "user", "content": "hi"}],
        schema=INTERVIEW_QUESTION_SCHEMA,
        schema_name=INTERVIEW_QUESTION_SCHEMA_NAME,
        model="claude-opus-5",
    )
    params = _provider()._build_params(request)

    system = params["system"]
    assert len(system) == 2
    assert system[0]["cache_control"] == {"type": "ephemeral"}
    assert system[1]["text"] == "VOLATILE"
    # Putting cache_control on the volatile block would defeat the purpose.
    assert "cache_control" not in system[1]


def test_request_omits_sampling_parameters() -> None:
    """Claude Opus 5 rejects temperature/top_p/top_k with a 400."""
    request = GenerationRequest(
        system="S",
        messages=[{"role": "user", "content": "hi"}],
        schema=INTERVIEW_QUESTION_SCHEMA,
        schema_name=INTERVIEW_QUESTION_SCHEMA_NAME,
        model="claude-opus-5",
    )
    params = _provider()._build_params(request)
    for forbidden in ("temperature", "top_p", "top_k"):
        assert forbidden not in params


def test_request_carries_effort_and_structured_output() -> None:
    request = GenerationRequest(
        system="S",
        task="T",
        messages=[{"role": "user", "content": "hi"}],
        schema=INTERVIEW_QUESTION_SCHEMA,
        schema_name=INTERVIEW_QUESTION_SCHEMA_NAME,
        model="claude-opus-5",
        effort="low",
    )
    params = _provider()._build_params(request)

    assert params["model"] == "claude-opus-5"
    assert params["output_config"]["effort"] == "low"
    assert params["output_config"]["format"]["type"] == "json_schema"
    assert params["output_config"]["format"]["schema"] == INTERVIEW_QUESTION_SCHEMA


def test_an_empty_task_does_not_add_a_second_block() -> None:
    request = GenerationRequest(
        system="S",
        messages=[{"role": "user", "content": "hi"}],
        schema=INTERVIEW_QUESTION_SCHEMA,
        schema_name=INTERVIEW_QUESTION_SCHEMA_NAME,
        model="claude-opus-5",
    )
    params = _provider()._build_params(request)
    assert len(params["system"]) == 1


# ----------------------------------------------------------------------
# Factory
# ----------------------------------------------------------------------


def test_echo_is_the_default_provider() -> None:
    provider = create_llm_provider(Settings(_env_file=None))
    assert provider.name == "echo"


def test_anthropic_requires_a_key() -> None:
    with pytest.raises(ValueError, match="LLM_API_KEY"):
        Settings(_env_file=None, llm_provider="anthropic", llm_api_key="")
