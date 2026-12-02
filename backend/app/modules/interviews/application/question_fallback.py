"""Grounded question when DeepSeek cannot start inference in time."""

from __future__ import annotations

import re
from typing import Any

from app.modules.interviews.domain.entities.interview import InterviewSession
from app.modules.interviews.domain.services.matching_policy import question_target
from app.modules.interviews.application.question_strategy import question_category, retrieve_references


def _excerpt(text: str, *, index: int) -> str:
    lines = []
    for line in text.splitlines():
        clean = re.sub(r"^[\s\-•*\d.、）)]+", "", line).strip()
        if "：" in clean and clean.index("：") < 12:
            clean = clean.split("：", 1)[1].strip()
        if len(clean) >= 4:
            lines.append(clean)
    source = lines[index % len(lines)] if lines else text.strip()
    return source[:40].rstrip("，。；;,. ")


def build_fallback_question(
    session: InterviewSession, *, allow_followup: bool
) -> dict[str, Any]:
    """Use only submitted material; never assert a relationship not in it."""
    jd_point = _excerpt(session.jd_text, index=session.question_count)
    resume_point = _excerpt(session.resume_text, index=session.question_count)
    previous = session.questions[-1] if session.questions else None
    if question_category(session) == "technical":
        references = retrieve_references(session)
        point = _excerpt(references[0].text if references else session.jd_text + "\n" + session.resume_text, index=session.question_count)
        angles = ("核心原理是什么", "适用边界是什么", "常见失效原因是什么", "如何验证它的正确性")
        return {
            "question": f"关于“{point}”，{angles[session.question_count % len(angles)]}？",
            "is_followup": False, "focus_jd_point": jd_point, "focus_resume_point": resume_point,
            "rationale": "当前使用本地备用问题，按题库片段或岗位与简历的技术内容生成技术题。",
        }
    last_answer = previous.answer_text.strip() if previous and previous.answer_text else ""
    is_followup = bool(allow_followup and last_answer and len(last_answer) < 40)
    target = question_target(session, is_followup=is_followup)
    if target is not None:
        jd_point = target.jd_requirement
        resume_point = target.resume_evidence[0] if target.resume_evidence else ""
        if is_followup:
            question = "你刚才的回答比较概括，能具体说说你个人的做法和结果吗？"
        else:
            # Rotate angles for a requirement rather than repeating a template.
            count = sum(not q.is_followup and q.requirement_id == target.id for q in session.questions)
            angles = (
                "你有哪些相关经验可以举例说明？",
                "如果接到相关任务，你会怎样澄清需求？",
                "处理相关任务时，你会如何选择方案？",
                "你会如何验证相关工作的效果？",
                "相关工作出现问题时，你会如何定位原因？",
                "你会如何与其他成员协作完成相关工作？",
                "如果时间或资源有限，你会怎样取舍？",
                "回顾相关经历，你最希望改进哪一点？",
            )
            context = f"结合简历中的“{resume_point[:40]}”，" if resume_point else ""
            question = f"围绕岗位要求“{jd_point[:40]}”，{context}{angles[count % len(angles)]}"
        return {
            "question": question, "is_followup": is_followup,
            "focus_jd_point": jd_point, "focus_resume_point": resume_point,
            "rationale": "模型服务暂未响应，按岗位要求和已核实的材料摘录生成备用问题。",
        }
    if allow_followup and last_answer and len(last_answer) < 40:
        question = "你刚才的回答比较概括，能具体说说你个人的做法和结果吗？"
        is_followup = True
        if previous:
            jd_point = previous.focus_jd_point or jd_point
            resume_point = previous.focus_resume_point or resume_point
    elif not session.questions:
        question = (
            f"岗位要求提到“{jd_point}”，简历写到“{resume_point}”。"
            "你认为这段经历如何对应岗位要求？"
        )
        is_followup = False
    else:
        question = (
            f"围绕岗位要求“{jd_point}”，请结合简历中的“{resume_point}”"
            "说明你亲自负责的一项工作。"
        )
        is_followup = False
    return {
        "question": question,
        "is_followup": is_followup,
        "focus_jd_point": jd_point,
        "focus_resume_point": resume_point,
        "rationale": "模型服务暂未响应，使用岗位和简历原文生成备用问题。",
    }
