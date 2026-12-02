"""Interview session domain model.

This is the state the requirements doc's rules operate on:

* §4.1 two end modes, only one selectable
* §4.2 every question the AI explicitly asks counts, *including follow-ups*
* §4.2 the countdown starts when question 1 begins playing and covers asking,
  answering and generation time
* §4.2 time expiry must not cut off an in-flight answer — 60s grace
* §4.2 a single recording is capped at 2 minutes

The model holds state; :mod:`app.modules.interviews.application.interview_service` holds the rules.
Keeping them apart is what makes the rules unit-testable without HTTP.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from enum import StrEnum
from uuid import uuid4
from typing import Literal

from pydantic import BaseModel, Field

from app.modules.interviews.domain.entities.report import InterviewReport
from app.modules.interviews.domain.entities.material_match import MaterialMatch
from app.application.ports.question_banks import QuestionBankSnapshot

__all__ = [
    "DEFAULT_DURATION_MINUTES",
    "DEFAULT_QUESTION_COUNT",
    "ALLOWED_DURATIONS_MINUTES",
    "ALLOWED_QUESTION_COUNTS",
    "EndMode",
    "EndReason",
    "InterviewSession",
    "Question",
    "SessionStatus",
    "utcnow",
]

#: Spec §4.1 presets. The UI offers exactly these.
ALLOWED_DURATIONS_MINUTES: tuple[int, ...] = (5, 10, 15)
ALLOWED_QUESTION_COUNTS: tuple[int, ...] = (3, 5, 8)
DEFAULT_DURATION_MINUTES = 10
DEFAULT_QUESTION_COUNT = 5


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class EndMode(StrEnum):
    BY_TIME = "by_time"
    BY_QUESTION_COUNT = "by_question_count"


class InterviewFormat(StrEnum):
    PROJECT = "project"
    TECHNICAL = "technical"
    PRESSURE = "pressure"


class SessionStatus(StrEnum):
    #: Materials captured, countdown not started yet.
    CREATED = "created"
    IN_PROGRESS = "in_progress"
    #: Countdown reached zero. No new questions, but the answer already being
    #: recorded may still be submitted (spec §4.2: 不突然切断当前回答).
    EXPIRING = "expiring"
    #: No further questions. A report can now be generated.
    FINISHED = "finished"


class EndReason(StrEnum):
    QUESTION_LIMIT = "question_limit"
    TIME_LIMIT = "time_limit"
    USER_ENDED = "user_ended"


class Question(BaseModel):
    """One asked question — main or follow-up.

    ``index`` is the display index and counts follow-ups, matching the spec's
    "第 2 / 5 题" counter.
    """

    id: str = Field(default_factory=lambda: uuid4().hex)
    index: int
    text: str
    is_followup: bool = False
    parent_question_id: str | None = None
    #: Which JD requirement and resume experience this question targets.
    #: Populated so the UI can show the focus panel and a reviewer can check
    #: that questions really are grounded in the user's material.
    focus_jd_point: str = ""
    focus_resume_point: str = ""
    rationale: str = ""
    requirement_id: str = ""
    category: Literal["project", "technical"] = "project"
    reference_document_ids: list[str] = Field(default_factory=list)
    reference_chunk_ids: list[str] = Field(default_factory=list)

    asked_at: datetime = Field(default_factory=utcnow)
    #: The user's *confirmed* answer, after any transcript edits. Only set
    #: once the user submits; the report quotes this field, never a draft.
    answer_text: str | None = None
    answered_at: datetime | None = None

    @property
    def is_answered(self) -> bool:
        return self.answer_text is not None and self.answer_text.strip() != ""


class InterviewSession(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex)
    jd_text: str
    resume_text: str
    jd_material_id: str | None = None
    resume_material_id: str | None = None
    jd_material_title: str = ""
    resume_material_title: str = ""
    interview_format: InterviewFormat = InterviewFormat.PROJECT
    question_bank: QuestionBankSnapshot | None = None
    # Optional for sessions persisted before material matching was introduced.
    material_match: MaterialMatch | None = None

    mode: EndMode
    #: Exactly one of these is set, matching ``mode``.
    duration_minutes: int | None = None
    question_limit: int | None = None

    status: SessionStatus = SessionStatus.CREATED
    created_at: datetime = Field(default_factory=utcnow)

    #: Set from the client-reported playback start, clamped server-side.
    started_at: datetime | None = None
    #: ``started_at + duration``. None in question-count mode.
    expires_at: datetime | None = None
    #: ``expires_at + grace``. The hard stop for accepting answers.
    overrun_deadline: datetime | None = None

    ended_at: datetime | None = None
    end_reason: EndReason | None = None

    questions: list[Question] = Field(default_factory=list)
    report: InterviewReport | None = None

    # ------------------------------------------------------------------
    # Derived state
    # ------------------------------------------------------------------

    @property
    def question_count(self) -> int:
        """Questions asked so far. Follow-ups included, per spec §4.2."""
        return len(self.questions)

    @property
    def answered_count(self) -> int:
        return sum(1 for question in self.questions if question.is_answered)

    @property
    def current_question(self) -> Question | None:
        """The most recent question — the one awaiting an answer."""
        return self.questions[-1] if self.questions else None

    @property
    def pending_question(self) -> Question | None:
        """The latest question if it is still unanswered, else None.

        Used to tell "waiting on the user" from "waiting on generation".
        """
        current = self.current_question
        return current if current is not None and not current.is_answered else None

    @property
    def is_finished(self) -> bool:
        return self.status == SessionStatus.FINISHED

    def followup_count_for(self, parent_id: str) -> int:
        return sum(1 for q in self.questions if q.parent_question_id == parent_id)

    def has_time_expired(self, *, now: datetime) -> bool:
        return self.expires_at is not None and now >= self.expires_at

    def has_passed_overrun(self, *, now: datetime) -> bool:
        return self.overrun_deadline is not None and now >= self.overrun_deadline

    def seconds_until_expiry(self, *, now: datetime) -> int | None:
        if self.expires_at is None:
            return None
        return max(0, int((self.expires_at - now).total_seconds()))

    def transcript_for_llm(self) -> list[dict[str, str]]:
        """Render the Q&A so far in the convention providers expect.

        See :mod:`app.infrastructure.ai.echo_provider` — assistant turns are questions,
        user turns are answers.
        """
        turns: list[dict[str, str]] = []
        for question in self.questions:
            turns.append({"role": "assistant", "content": question.text})
            if question.is_answered:
                turns.append({"role": "user", "content": question.answer_text or ""})
        return turns

    @staticmethod
    def compute_expiry(
        started_at: datetime,
        duration_minutes: int,
        overrun_grace_seconds: int,
    ) -> tuple[datetime, datetime]:
        expires_at = started_at + timedelta(minutes=duration_minutes)
        return expires_at, expires_at + timedelta(seconds=overrun_grace_seconds)
