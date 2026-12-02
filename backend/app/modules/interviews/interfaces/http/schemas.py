"""Request/response shapes for the interviews API.

Domain models (:mod:`app.modules.interviews.domain.entities.interview`) are stored state; these
are what travels over the wire. :class:`SessionView` exists so the client
never has to re-derive timing rules — ``seconds_remaining``, ``can_answer``
and ``should_warn_time`` are computed server-side against the server clock,
which is the whole point of keeping timer authority on the backend.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field, model_validator

from app.core.config import Settings
from app.modules.interviews.domain.entities.material_match import MaterialMatch
from app.modules.interviews.domain.entities.interview import (
    EndMode,
    InterviewFormat,
    EndReason,
    InterviewSession,
    Question,
    SessionStatus,
    utcnow,
)

__all__ = [
    "AnswerOutcomeView",
    "CreateSessionRequest",
    "SessionListLimits",
    "SessionHistoryItem",
    "SessionHistoryPage",
    "SessionView",
    "StartRequest",
    "SubmitAnswerRequest",
    "build_history_item",
    "build_session_view",
]


class CreateSessionRequest(BaseModel):
    interview_format: InterviewFormat = InterviewFormat.PROJECT
    question_bank_id: str | None = Field(default=None, min_length=1)
    jd_text: str = Field(default="", max_length=200_000)
    resume_text: str = Field(default="", max_length=200_000)
    jd_material_id: str | None = Field(default=None, min_length=1)
    resume_material_id: str | None = Field(default=None, min_length=1)
    mode: EndMode
    #: Required when ``mode`` is ``by_time``; must be one of the presets.
    duration_minutes: int | None = None
    #: Required when ``mode`` is ``by_question_count``; must be one of the presets.
    question_limit: int | None = None

    @model_validator(mode="after")
    def _materials_present(self):
        for kind in ("jd", "resume"):
            text = getattr(self, f"{kind}_text").strip()
            material_id = getattr(self, f"{kind}_material_id")
            if not text and not material_id:
                raise ValueError("请选择材料或填写内容。")
            if text and material_id:
                raise ValueError("库材料和临时文本不能同时提供，请选择一种来源。")
        return self


class StartRequest(BaseModel):
    #: When question 1 actually began playing, per the client. Optional — the
    #: server falls back to its own clock, clamped either way.
    client_started_at: datetime | None = None


class SubmitAnswerRequest(BaseModel):
    question_id: str
    #: The user-confirmed text, after any transcript edits.
    answer_text: str = Field(min_length=1)


class AnswerOutcomeView(BaseModel):
    """Response to submitting an answer.

    ``finished`` and ``next_question`` are distinct signals: when a generation
    call fails the endpoint returns 502 and neither is sent, but the answer is
    already persisted — so no combination of these two fields ever means
    "your answer was lost".
    """

    session: "SessionView"
    finished: bool
    next_question: Question | None = None


class SessionListLimits(BaseModel):
    """Client-facing limits, so the UI does not hardcode spec constants."""

    max_answer_seconds: int
    overrun_grace_seconds: int
    time_warning_seconds: int
    max_followups_per_question: int


class SessionHistoryItem(BaseModel):
    interview_format: InterviewFormat = InterviewFormat.PROJECT
    id: str
    status: SessionStatus
    mode: EndMode
    created_at: datetime
    started_at: datetime | None
    ended_at: datetime | None
    question_count: int
    answered_count: int
    duration_minutes: int | None
    question_limit: int | None
    end_reason: EndReason | None
    has_report: bool
    jd_preview: str


class SessionHistoryPage(BaseModel):
    items: list[SessionHistoryItem]
    has_more: bool
    next_offset: int | None


def build_history_item(session: InterviewSession) -> SessionHistoryItem:
    compact_jd = " ".join(session.jd_text.split())
    return SessionHistoryItem(
        interview_format=session.interview_format,
        id=session.id,
        status=session.status,
        mode=session.mode,
        created_at=session.created_at,
        started_at=session.started_at,
        ended_at=session.ended_at,
        question_count=session.question_count,
        answered_count=session.answered_count,
        duration_minutes=session.duration_minutes,
        question_limit=session.question_limit,
        end_reason=session.end_reason,
        has_report=session.report is not None,
        jd_preview=compact_jd[:120],
    )


class SessionView(BaseModel):
    interview_format: InterviewFormat = InterviewFormat.PROJECT
    question_bank_id: str | None = None
    question_bank_title: str = ""
    id: str
    status: SessionStatus
    mode: EndMode
    jd_text: str
    resume_text: str
    jd_material_id: str | None = None
    resume_material_id: str | None = None
    jd_material_title: str = ""
    resume_material_title: str = ""
    material_match: MaterialMatch | None = None

    question_count: int
    answered_count: int
    duration_minutes: int | None
    question_limit: int | None

    started_at: datetime | None
    expires_at: datetime | None
    overrun_deadline: datetime | None
    #: Server clock at response time. The client uses this once to compute an
    #: offset, then ticks locally — correct even if the user's clock is wrong.
    server_now: datetime
    seconds_remaining: int | None
    #: True within the warning window before expiry (spec §4.2).
    should_warn_time: bool

    current_question: Question | None
    questions: list[Question]

    end_reason: EndReason | None
    has_report: bool

    #: There is a pending question to answer.
    can_answer: bool
    #: No pending question and not finished — the client should request one.
    can_ask_next: bool

    limits: SessionListLimits


def build_session_view(
    session: InterviewSession,
    *,
    settings: Settings,
    now: datetime | None = None,
) -> SessionView:
    now = now or utcnow()
    seconds_remaining = session.seconds_until_expiry(now=now)
    pending = session.pending_question

    return SessionView(
        interview_format=session.interview_format,
        question_bank_id=session.question_bank.id if session.question_bank else None,
        question_bank_title=session.question_bank.title if session.question_bank else "",
        id=session.id,
        status=session.status,
        mode=session.mode,
        jd_text=session.jd_text,
        resume_text=session.resume_text,
        jd_material_id=session.jd_material_id,
        resume_material_id=session.resume_material_id,
        jd_material_title=session.jd_material_title,
        resume_material_title=session.resume_material_title,
        material_match=session.material_match,
        question_count=session.question_count,
        answered_count=session.answered_count,
        duration_minutes=session.duration_minutes,
        question_limit=session.question_limit,
        started_at=session.started_at,
        expires_at=session.expires_at,
        overrun_deadline=session.overrun_deadline,
        server_now=now,
        seconds_remaining=seconds_remaining,
        should_warn_time=(
            seconds_remaining is not None
            and seconds_remaining <= settings.time_warning_seconds
        ),
        current_question=session.current_question,
        questions=session.questions,
        end_reason=session.end_reason,
        has_report=session.report is not None,
        can_answer=pending is not None and not session.is_finished,
        can_ask_next=pending is None and not session.is_finished,
        limits=SessionListLimits(
            max_answer_seconds=settings.max_answer_seconds,
            overrun_grace_seconds=settings.overrun_grace_seconds,
            time_warning_seconds=settings.time_warning_seconds,
            max_followups_per_question=settings.max_followups_per_question,
        ),
    )
