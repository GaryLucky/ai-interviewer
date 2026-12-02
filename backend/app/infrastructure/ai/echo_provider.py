"""Offline provider: deterministic, canned, no network.

Purpose is twofold, and both matter:

1. **The app is demoable and testable with no API key.** Everything except
   question *quality* works end to end.
2. **It preserves requirements doc §8 step 1** (跑通流程 with preset questions)
   as a permanent, switchable capability rather than a throwaway stage.

It is deliberately not a stub that returns empty data: it reads the same
message convention the real provider does, so the follow-up path, the
question counter and the report citations all exercise real code.

Message convention used by every caller (see ``modules/interviews/application/prompts.py``):
``assistant`` turns are previously asked questions, ``user`` turns are answers.
The number of assistant turns therefore equals the number of questions asked.
"""

from __future__ import annotations

from typing import Any, Callable, Sequence

from app.application.ports.llm import (
    GenerationRequest,
    GenerationResult,
    LLMError,
    Message,
)
from app.application.ports.schema_names import (
    INTERVIEW_QUESTION_SCHEMA_NAME,
    INTERVIEW_REPORT_SCHEMA_NAME,
)

__all__ = ["EchoProvider"]

#: Answers shorter than this are treated as "too vague" and get a follow-up.
#: Mirrors the spec's 回答过于笼统时可追问 rule.
VAGUE_ANSWER_CHARS = 40

PRESET_QUESTIONS: tuple[str, ...] = (
    "请先用两分钟介绍一下你自己，重点讲和这个岗位最相关的一段经历。",
    "简历里提到的那个项目，你具体负责哪一部分？说清楚你个人的产出。",
    "这个岗位要求的能力里，你认为自己最强的是哪一项？请举一个具体例子。",
    "讲一次你在项目里遇到的最大困难，你当时是怎么处理的，最后结果如何？",
    "如果让你重新做一遍那个项目，你会在哪些地方做出不同的选择？为什么？",
    "你对我们这个岗位所在的业务方向有什么了解？你希望从中获得什么？",
    "说说一次你和他人意见不合的经历，你是怎么推动事情往前走的？",
    "你接下来的职业规划是什么？这个岗位在其中的位置是什么？",
)


def _last_user_message(messages: Sequence[Message]) -> str:
    for message in reversed(messages):
        if message.get("role") == "user":
            return str(message.get("content", ""))
    return ""


def _questions_asked(messages: Sequence[Message]) -> int:
    return sum(1 for message in messages if message.get("role") == "assistant")


class EchoProvider:
    """Returns deterministic canned data shaped like the real schemas."""

    name = "echo"
    #: No vision, so the JD-image endpoint reports a clear "not available"
    #: instead of failing after the user has already picked a file.
    supports_images = False

    def __init__(self) -> None:
        self._handlers: dict[str, Callable[[GenerationRequest], dict[str, Any]]] = {
            INTERVIEW_QUESTION_SCHEMA_NAME: self._question,
            INTERVIEW_REPORT_SCHEMA_NAME: self._report,
        }

    async def generate_structured(self, request: GenerationRequest) -> GenerationResult:
        handler = self._handlers.get(request.schema_name)
        if handler is None:
            known = ", ".join(sorted(self._handlers))
            raise LLMError(
                f"EchoProvider has no canned data for schema {request.schema_name!r}. "
                f"Known schemas: {known}.",
                retryable=False,
            )
        return GenerationResult(
            data=handler(request),
            model="echo",
            usage={"input_tokens": 0, "output_tokens": 0},
        )

    async def extract_text_from_image(
        self,
        image: bytes,
        *,
        media_type: str,
        instruction: str,
        model: str,
    ) -> str:
        raise LLMError(
            "当前使用的离线模式（LLM_PROVIDER=echo）不支持图片识别，"
            "请改为粘贴 JD 文本，或切换到支持图片的模型。",
            retryable=False,
        )

    async def aclose(self) -> None:
        return None

    # ------------------------------------------------------------------
    # Canned payloads
    # ------------------------------------------------------------------

    def _question(self, request: GenerationRequest) -> dict[str, Any]:
        """Mirror the real provider: decide the follow-up in the same call.

        A short answer produces a follow-up, which is what makes the
        follow-up path (including its cap) testable offline.
        """
        index = _questions_asked(request.messages)
        answer = _last_user_message(request.messages).strip()
        vague = bool(answer) and len(answer) < VAGUE_ANSWER_CHARS

        if vague:
            return {
                "question": "你刚才的回答比较概括。能具体说说你个人的做法和可衡量的结果吗？",
                "is_followup": True,
                "focus_jd_point": "岗位核心要求（离线预设）",
                "focus_resume_point": "简历相关经历（离线预设）",
                "rationale": "上一题回答偏短，缺少具体做法或结果。",
            }

        return {
            "question": PRESET_QUESTIONS[index % len(PRESET_QUESTIONS)],
            "is_followup": False,
            "focus_jd_point": "岗位核心要求（离线预设）",
            "focus_resume_point": "简历相关经历（离线预设）",
            "rationale": "EchoProvider 预设题目，用于无 API key 时跑通流程。",
        }

    def _report(self, request: GenerationRequest) -> dict[str, Any]:
        pairs = _qa_pairs(request.messages)
        if not pairs:
            return {
                "job_match_points": [],
                "answer_highlights": [],
                "improvements": [],
                "action_items": [],
                "insufficient_material": True,
                "insufficient_reason": "本次面试没有已提交的回答，无法生成有依据的反馈。",
            }

        return {
            "job_match_points": [
                {
                    "jd_requirement": "岗位核心要求（离线预设）",
                    "evidence": f"你在第 {index} 题的回答中提到了相关经历：{answer[:60]}",
                    "source": "answer",
                }
                for index, (_, answer) in enumerate(pairs, start=1)
            ],
            "answer_highlights": [
                {
                    "question": question,
                    "highlight": f"回答给出了可追问的具体信息：{answer[:60]}",
                }
                for question, answer in pairs
            ],
            "improvements": [
                {
                    "issue": "部分回答缺少可衡量的结果。",
                    "suggestion": "用「做法 + 结果 + 数字」的结构重述一遍。",
                }
            ],
            "action_items": [
                "下一次练习时，每道题都补上一个具体数字或结果。",
                "把简历里与岗位最相关的一段经历压缩到 90 秒内讲完。",
            ],
            "insufficient_material": False,
            "insufficient_reason": "",
        }


def _qa_pairs(messages: Sequence[Message]) -> list[tuple[str, str]]:
    """Pair each assistant question with the user answer that followed it."""
    pairs: list[tuple[str, str]] = []
    pending: str | None = None
    for message in messages:
        role = message.get("role")
        content = str(message.get("content", "")).strip()
        if role == "assistant":
            pending = content
        elif role == "user" and pending is not None and content:
            pairs.append((pending, content))
            pending = None
    return pairs
