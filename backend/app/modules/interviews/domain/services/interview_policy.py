"""Pure interview rules, independent of HTTP and persistence."""

from datetime import datetime

from app.modules.interviews.domain.entities.interview import (
    DEFAULT_QUESTION_COUNT,
    EndMode,
    EndReason,
    InterviewSession,
)


def should_finish(session: InterviewSession, *, now: datetime) -> bool:
    if session.mode == EndMode.BY_QUESTION_COUNT:
        return session.answered_count >= (session.question_limit or DEFAULT_QUESTION_COUNT)
    return session.has_passed_overrun(now=now) or session.has_time_expired(now=now)


def finish_reason(session: InterviewSession) -> EndReason:
    return EndReason.TIME_LIMIT if session.mode == EndMode.BY_TIME else EndReason.QUESTION_LIMIT


def followup_parent_id(session: InterviewSession) -> str | None:
    latest = session.current_question
    if latest is None:
        return None
    return latest.parent_question_id or latest.id


def followup_allowed(session: InterviewSession, *, max_per_question: int) -> bool:
    if max_per_question <= 0:
        return False
    parent_id = followup_parent_id(session)
    return parent_id is not None and session.followup_count_for(parent_id) < max_per_question
