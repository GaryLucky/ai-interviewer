"""Prompt construction and JSON schemas for AI generation.

Two things are deliberate here.

**One cacheable prefix.** :func:`build_system_prompt` produces text that is
byte-identical across every call in a session — question generation, follow-up
routing and the final report all send the same string. The per-call wording
goes in ``GenerationRequest.task``, which renders *after* the cache
breakpoint. That is what makes prompt caching actually hit instead of
silently re-billing the JD and resume on every turn.

**Schemas stick to the portable subset.** Anthropic structured outputs reject
``minLength``/``maxLength``/``minimum``/``maximum``/``minItems``/``maxItems``,
and require ``additionalProperties: false`` with an explicit ``required`` on
every object. Constraints are expressed as enums and instructions instead, so
the same schemas also describe the offline provider's canned data.
"""

from __future__ import annotations

import json
from typing import Any

from app.modules.interviews.domain.entities.interview import EndMode, InterviewSession
from app.application.ports.llm import Effort, GenerationRequest
from app.modules.interviews.domain.services.matching_policy import select_question_target
from app.modules.interviews.application.question_strategy import question_category, strategy_instruction
from app.application.ports.schema_names import (
    INTERVIEW_QUESTION_SCHEMA_NAME,
    INTERVIEW_REPORT_SCHEMA_NAME,
)

__all__ = [
    "INTERVIEW_QUESTION_SCHEMA",
    "INTERVIEW_REPORT_SCHEMA",
    "FIRST_TURN_PROMPT",
    "build_question_request",
    "build_report_request",
    "build_system_prompt",
]

#: Sent as the only user turn when no question has been asked yet. The API
#: requires a leading user message, and echo relies on "zero assistant turns"
#: rather than on this text.
FIRST_TURN_PROMPT = "现在开始面试，请提出第一道题。"

# ----------------------------------------------------------------------
# Output budgets
# ----------------------------------------------------------------------
#
# These are deliberately generous, and that is not cosmetic. `max_tokens` caps
# *everything the model generates for one response*, and on reasoning models
# the hidden reasoning tokens are drawn from the same budget. Measured on
# DeepSeek with its default effort (`high`), a short question ate ~250
# reasoning tokens before any answer text; with a 512-token budget the
# reasoning consumed the whole allowance and `content` came back empty.
#
# The cost of headroom is zero — `max_tokens` is a ceiling, not a target, so
# nothing is billed for the unused remainder.

#: One interview question. Cheap to over-provision and it runs inside the
#: interview loop, so a truncated question would be immediately visible.
QUESTION_MAX_TOKENS = 4096
#: The final report — four sections with citations. Above the Anthropic
#: provider's 16000 streaming threshold, so that path streams.
REPORT_MAX_TOKENS = 16384

# ----------------------------------------------------------------------
# Wait budgets
# ----------------------------------------------------------------------
#
# `timeout x attempts` is the worst case the user sits through. The two call
# sites want opposite tradeoffs, so each sets its own — see the docstring on
# `OpenAICompatibleProvider._post` for why attempts are the lever and timeout
# is the cost.
#
# An interactive question cannot sit in DeepSeek's inference queue for minutes.
# After two short attempts, InterviewService generates a grounded local question.
QUESTION_TIMEOUT_SECONDS = 12.0
QUESTION_MAX_ATTEMPTS = 2

# The report is generated once, at the end, and can legitimately take longer
# (high effort, four sections). Fewer, longer attempts — worst case ~254s,
# which stays under the renderer's 300s ceiling.
REPORT_TIMEOUT_SECONDS = 60.0
REPORT_MAX_ATTEMPTS = 4


# ----------------------------------------------------------------------
# JSON schemas
# ----------------------------------------------------------------------

INTERVIEW_QUESTION_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "question": {
            "type": "string",
            "description": "面试官要说出的一句话，只包含一个主要问题，适合语音朗读。",
        },
        "is_followup": {
            "type": "boolean",
            "description": "这道题是否是对上一道题的追问。",
        },
        "focus_jd_point": {
            "type": "string",
            "description": "这道题对应的 JD 要求原文摘录；没有对应项时留空字符串。",
        },
        "focus_resume_point": {
            "type": "string",
            "description": "这道题对应的简历经历原文摘录；没有对应项时留空字符串。",
        },
        "rationale": {
            "type": "string",
            "description": "一句话说明为什么问这道题。",
        },
    },
    "required": [
        "question",
        "is_followup",
        "focus_jd_point",
        "focus_resume_point",
        "rationale",
    ],
    "additionalProperties": False,
}

INTERVIEW_REPORT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "job_match_points": {
            "type": "array",
            "description": "岗位匹配点：简历或回答中与 JD 要求对应的内容。",
            "items": {
                "type": "object",
                "properties": {
                    "jd_requirement": {"type": "string"},
                    "evidence": {
                        "type": "string",
                        "description": "支撑该匹配点的原文依据；没有依据时说明无法判断。",
                    },
                    "source": {
                        "type": "string",
                        "enum": ["resume", "answer", "insufficient"],
                    },
                },
                "required": ["jd_requirement", "evidence", "source"],
                "additionalProperties": False,
            },
        },
        "answer_highlights": {
            "type": "array",
            "description": "回答亮点：具体到某道题、某段回答。",
            "items": {
                "type": "object",
                "properties": {
                    "question": {"type": "string"},
                    "highlight": {"type": "string"},
                },
                "required": ["question", "highlight"],
                "additionalProperties": False,
            },
        },
        "improvements": {
            "type": "array",
            "description": "待改进点：表达不清、缺少结果或未覆盖的 JD 要求。",
            "items": {
                "type": "object",
                "properties": {
                    "issue": {"type": "string"},
                    "suggestion": {"type": "string"},
                },
                "required": ["issue", "suggestion"],
                "additionalProperties": False,
            },
        },
        "action_items": {
            "type": "array",
            "description": "行动建议：下一次练习可以采用的改进方法。",
            "items": {"type": "string"},
        },
        "insufficient_material": {
            "type": "boolean",
            "description": "材料不足以做出判断时为 true。",
        },
        "insufficient_reason": {
            "type": "string",
            "description": "材料不足的原因；材料充足时留空字符串。",
        },
    },
    "required": [
        "job_match_points",
        "answer_highlights",
        "improvements",
        "action_items",
        "insufficient_material",
        "insufficient_reason",
    ],
    "additionalProperties": False,
}


# ----------------------------------------------------------------------
# Prompts
# ----------------------------------------------------------------------

_PERSONA_AND_RULES = """\
你是一位经验丰富的面试官，正在为一位求职者做一次模拟面试。求职者会听到你朗读问题，\
然后用口语作答，所以你的语言必须简短、自然、适合朗读。

你必须遵守以下规则：

1. 提问必须结合下面的岗位 JD 和求职者简历，不要问通用题。
2. 第一道题围绕 JD 核心要求提问；有简历证据时结合相关经历，没有证据时询问是否有相关经验，不能假设候选人做过。
3. 之后的每一道题都要参考求职者已经提交的回答。
4. 如果某个回答过于笼统，就追问具体做法、结果或个人贡献，不要泛泛而问。
5. 同一场面试内不要重复提问。
6. 简历里没有写过的经历，绝对不能当作事实来说。
7. 一次只提出一个主要问题，不要在一句话里塞多个问题。
8. 只输出要求的结构化内容，不要额外寒暄。
"""

_REPORT_RULES = """\
你正在为一次已经结束的模拟面试写反馈。反馈必须引用真实的材料和回答作为依据。

你必须遵守以下规则：

1. 每一条结论都要能对应到具体的 JD 要求、简历内容或某道题的回答。
2. 找不到依据时，就直说无法判断，不要编造。
3. 不要输出录用概率，不要给出没有依据的精确分数。
4. 待改进点要具体，指出是表达不清、缺少结果，还是没覆盖到某条 JD 要求。
5. 行动建议要能让求职者在下次练习里直接照做。
"""


def build_system_prompt(*, jd_text: str, resume_text: str) -> str:
    """Build the cacheable prefix shared by every call in one session.

    Kept byte-identical across call types on purpose — see the module
    docstring. Anything that varies per call belongs in ``task``.
    """
    return (
        f"{_PERSONA_AND_RULES}\n"
        f"{_REPORT_RULES}\n"
        "===== 岗位 JD =====\n"
        f"{jd_text.strip()}\n\n"
        "===== 求职者简历 =====\n"
        f"{resume_text.strip()}\n"
    )


def _mode_hint(session: InterviewSession) -> str:
    if session.mode == EndMode.BY_TIME:
        return f"本次面试限时 {session.duration_minutes} 分钟。"
    return f"本次面试计划提问 {session.question_limit} 道。"


def _transcript(session: InterviewSession) -> list[dict[str, str]]:
    turns = session.transcript_for_llm()
    return turns or [{"role": "user", "content": FIRST_TURN_PROMPT}]


def build_question_request(
    session: InterviewSession,
    *,
    model: str,
    effort: Effort = "medium",
    allow_followup: bool = True,
) -> GenerationRequest:
    """Request the next question.

    Deciding whether to follow up happens *here*, in the same call, rather
    than as a separate routing request. Measured against the live API, a
    second round-trip per answer doubled latency and doubled the chance of
    hitting a transient 503 — for a decision the model can make with the
    context it already has.

    ``allow_followup`` is False once the per-topic cap is spent, so the model
    is told to move on instead of being silently overridden afterwards.
    """
    if not session.questions:
        task = (
            "请提出开场第一题，围绕指定的岗位要求和可用简历证据。"
            "没有证据时先核实相关经验。把 is_followup 设为 false。"
        )
    else:
        task = (
            f"请决定接下来问什么。{_mode_hint(session)}\n"
            "不要重复已经问过的题目。\n"
        )
        if allow_followup:
            task += (
                "先判断求职者对最后一道题的回答是否过于笼统——"
                "缺少具体做法、缺少结果、或看不出个人贡献。\n"
                "如果确实笼统，就只针对这一点追问一句话，把 is_followup 设为 true，"
                "并在 focus_jd_point / focus_resume_point 里保留上一题对应的材料。\n"
                "如果回答已经足够具体，就提出新题，把 is_followup 设为 false。"
            )
        else:
            task += (
                "这个话题的追问次数已经用完，请直接提出新题，把 is_followup 设为 false。"
            )

    if question_category(session) == "technical":
        task = f"请提出第 {session.question_count + 1} 道技术题。不要重复已问的题目。"
        task += "可以针对上一题的技术缺口追问。" if allow_followup and session.questions else "请提出新题，is_followup 设为 false。"
    task += "\n" + strategy_instruction(session)
    target = select_question_target(session)
    if session.material_match:
        task += "\n\n材料匹配表（证据仅为简历陈述，尚未验证能力）：\n" + json.dumps(
            session.material_match.model_dump(mode="json"), ensure_ascii=False
        )
    if target:
        task += (
            f"\n若提出新主问题，必须围绕 requirement_id={target.id} 的岗位要求。"
            "focus_jd_point 使用该要求原文；focus_resume_point 仅引用该要求的简历证据。"
            "若证据为空，focus_resume_point 留空，不得引用无关经历或暗示候选人做过。"
            "优先核实 verification_points 中的内容。"
        )
        if session.questions:
            task += f"\n若决定追问，继续上一题 requirement_id={session.questions[-1].requirement_id}，不要切换要求。"

    return GenerationRequest(
        system=build_system_prompt(jd_text=session.jd_text, resume_text=session.resume_text),
        task=task,
        messages=_transcript(session),
        schema=INTERVIEW_QUESTION_SCHEMA,
        schema_name=INTERVIEW_QUESTION_SCHEMA_NAME,
        model=model,
        effort=effort,
        max_tokens=QUESTION_MAX_TOKENS,
        timeout_seconds=QUESTION_TIMEOUT_SECONDS,
        max_attempts=QUESTION_MAX_ATTEMPTS,
    )


def build_report_request(
    session: InterviewSession,
    *,
    model: str,
    effort: Effort = "high",
) -> GenerationRequest:
    """Request the four analytical sections.

    The fifth section (verbatim Q&A review) is *not* requested — the backend
    assembles it from stored answers so the user's own confirmed wording is
    reproduced exactly rather than paraphrased.
    """
    answered = session.answered_count
    match_context = ""
    if session.material_match:
        match_context = (
            "\n材料匹配表：\n" + json.dumps(session.material_match.model_dump(mode="json"), ensure_ascii=False)
            + "\n按岗位要求核对简历和实际回答。no_evidence仅表示未找到证据，不能直接判定不具备能力。"
            "匹配状态不是ready时，不得把待分析条目当作语义匹配结论。"
            "证据仅来自简历时，不要写成面试已经验证。\n"
        )
        match_context += "提问覆盖记录：\n" + json.dumps([
            {"requirement_id": q.requirement_id, "question_index": q.index, "answered": q.is_answered}
            for q in session.questions
        ], ensure_ascii=False)
    return GenerationRequest(
        system=build_system_prompt(jd_text=session.jd_text, resume_text=session.resume_text),
        task=(
            f"本场面试模式：{session.interview_format.value}；project 为项目面，technical 为技术知识面，pressure 为项目与技术交替。按实际问题类型评价回答，技术题关注原理是否准确，项目题关注证据与贡献。\n"
            f"本次面试共提出 {session.question_count} 道题，其中 {answered} 道有回答。\n"
            "请针对这位求职者与这个岗位的匹配情况写出反馈，包含四个部分："
            "岗位匹配点、回答亮点、待改进点、行动建议。\n"
            "不要输出问答回顾，那部分由系统单独整理。\n"
            f"如果可用于判断的材料不足，把 insufficient_material 设为 true，"
            f"并在 insufficient_reason 里说明原因。{match_context}"
        ),
        messages=_transcript(session),
        schema=INTERVIEW_REPORT_SCHEMA,
        schema_name=INTERVIEW_REPORT_SCHEMA_NAME,
        model=model,
        effort=effort,
        max_tokens=REPORT_MAX_TOKENS,
        timeout_seconds=REPORT_TIMEOUT_SECONDS,
        max_attempts=REPORT_MAX_ATTEMPTS,
    )
