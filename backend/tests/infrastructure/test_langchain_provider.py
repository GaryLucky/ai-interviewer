"""Offline contract tests for the active LangChain adapter."""

import asyncio

import pytest
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from app.core.config import Settings
from app.application.ports.llm import GenerationRequest, LLMError
from app.infrastructure.ai.factory import create_llm_provider
from app.infrastructure.ai.langchain_provider import LangChainProvider
from app.application.ports.schema_names import INTERVIEW_QUESTION_SCHEMA_NAME, MATERIAL_MATCH_SCHEMA_NAME
from app.modules.interviews.application.prompts import INTERVIEW_QUESTION_SCHEMA


VALID = {
    "question": "请谈谈你做过的接口优化。",
    "is_followup": False,
    "focus_jd_point": "接口性能",
    "focus_resume_point": "订单服务",
    "rationale": "考察具体经验",
}


class FakeRunnable:
    def __init__(self, results):
        self.results = iter(results)
        self.calls = 0
        self.messages = None

    async def ainvoke(self, messages):
        self.calls += 1
        self.messages = messages
        result = next(self.results)
        if isinstance(result, BaseException):
            raise result
        return result


def _request(**changes):
    values = dict(
        system="岗位和简历",
        task="提出一题",
        messages=[{"role": "user", "content": "开始"}],
        schema=INTERVIEW_QUESTION_SCHEMA,
        schema_name=INTERVIEW_QUESTION_SCHEMA_NAME,
        model="deepseek-flash",
        timeout_seconds=0.01,
        max_attempts=2,
    )
    values.update(changes)
    return GenerationRequest(**values)


def _provider(runnable):
    settings = Settings(_env_file=None, llm_provider="deepseek", llm_api_key="test-key")
    return LangChainProvider(settings, model_factory=lambda _: runnable)


@pytest.mark.asyncio
async def test_factory_uses_langchain_and_preserves_prompt_order():
    provider = create_llm_provider(
        Settings(_env_file=None, llm_provider="deepseek", llm_api_key="test-key")
    )
    assert isinstance(provider, LangChainProvider)
    await provider.aclose()

    import json

    runnable = FakeRunnable([AIMessage(content=json.dumps(VALID), usage_metadata={"input_tokens": 10, "output_tokens": 20, "total_tokens": 30})])
    provider = _provider(runnable)
    try:
        result = await provider.generate_structured(_request())
        assert result.data == VALID
        assert result.usage["input_tokens"] == 10
        assert isinstance(runnable.messages[0], SystemMessage)
        assert isinstance(runnable.messages[1], SystemMessage)
        assert isinstance(runnable.messages[2], HumanMessage)
    finally:
        await provider.aclose()


@pytest.mark.asyncio
async def test_invalid_schema_is_retried_then_succeeds():
    import json

    runnable = FakeRunnable([
        AIMessage(content='{"question":"缺字段"}'),
        AIMessage(content=json.dumps(VALID)),
    ])
    provider = _provider(runnable)
    try:
        result = await provider.generate_structured(_request())
        assert result.data == VALID
        assert runnable.calls == 2
    finally:
        await provider.aclose()


@pytest.mark.asyncio
async def test_empty_question_is_retried():
    import json

    runnable = FakeRunnable([
        AIMessage(content=json.dumps({**VALID, "question": "   "})),
        AIMessage(content=json.dumps(VALID)),
    ])
    provider = _provider(runnable)
    try:
        result = await provider.generate_structured(_request())
        assert result.data["question"] == VALID["question"]
        assert runnable.calls == 2
    finally:
        await provider.aclose()


@pytest.mark.asyncio
async def test_hung_call_is_bounded():
    class HungRunnable:
        calls = 0

        async def ainvoke(self, messages):
            self.calls += 1
            await asyncio.sleep(10)

    runnable = HungRunnable()
    provider = _provider(runnable)
    try:
        with pytest.raises(LLMError, match="超时"):
            await provider.generate_structured(_request())
        assert runnable.calls == 2
        with pytest.raises(LLMError, match="拥堵"):
            await provider.generate_structured(_request())
        assert runnable.calls == 2, "cooldown must avoid another queued request"
    finally:
        await provider.aclose()


@pytest.mark.asyncio
@pytest.mark.parametrize("schema_name", [INTERVIEW_QUESTION_SCHEMA_NAME, MATERIAL_MATCH_SCHEMA_NAME])
async def test_deepseek_question_disables_thinking(schema_name):
    settings = Settings(_env_file=None, llm_provider="deepseek", llm_api_key="test-key")
    provider = LangChainProvider(settings)
    try:
        runnable = provider._build_model(_request(schema_name=schema_name))
        assert runnable.kwargs["extra_body"] == {"thinking": {"type": "disabled"}}
        assert "reasoning_effort" not in runnable.kwargs
    finally:
        await provider.aclose()
