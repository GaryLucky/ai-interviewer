"""The interview state machine.

Every rule from requirements doc §4 lives here, in one place, with no HTTP or
framework dependency, so it can be unit-tested directly (see
``tests/modules/interviews/``). Routers only translate HTTP to calls on this
class.

Rules implemented:

* §4.1 exactly one end mode, validated against the preset values
* §4.2 follow-ups count as questions
* §4.2 the countdown starts when question 1 actually begins playing
* §4.2 expiry never cuts off an in-flight answer — 60s grace, then force-finish
* §4.2 once expired, no *new* question is asked
* §F2 vague answers get a follow-up, capped so the model cannot overshoot the
  user's chosen budget
* §F3 a failed generation never loses an already-submitted answer
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Callable

from app.core.config import Settings
from app.core.exceptions import (
    ConflictError,
    InvalidRequestError,
    NotFoundError,
    UpstreamError,
)
from app.modules.interviews.domain.entities.interview import (
    ALLOWED_DURATIONS_MINUTES,
    ALLOWED_QUESTION_COUNTS,
    DEFAULT_DURATION_MINUTES,
    DEFAULT_QUESTION_COUNT,
    EndMode,
    EndReason,
    InterviewSession,
    InterviewFormat,
    Question,
    SessionStatus,
    utcnow,
)
from app.modules.interviews.application.prompts import build_question_request
from app.modules.interviews.application.question_fallback import build_fallback_question
from app.modules.interviews.application.material_matching import MaterialMatchingStep, is_source_excerpt
from app.modules.interviews.domain.services.matching_policy import question_target
from app.modules.interviews.domain.repositories.interview import InterviewRepository
from app.modules.interviews.domain.services.interview_policy import (
    finish_reason,
    followup_allowed,
    followup_parent_id,
    should_finish,
)
from app.application.ports.llm import GenerationResult, LLMError, LLMProvider
from app.application.ports.question_banks import QuestionBankSnapshot
from app.modules.interviews.application.question_strategy import question_category, retrieve_references

__all__ = ["AnswerOutcome", "InterviewService"]

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class AnswerOutcome:
    """Result of submitting one answer.

    ``next_question`` is None both when the interview finished and when the
    follow-up question could not be generated — ``finished`` distinguishes
    them. On a generation failure the answer is already persisted, so the
    client can call :meth:`InterviewService.generate_next_question` to retry.
    """

    session: InterviewSession
    finished: bool
    next_question: Question | None


class InterviewService:
    def __init__(
        self,
        *,
        repository: InterviewRepository,
        llm: LLMProvider,
        settings: Settings,
        clock: Callable[[], datetime] = utcnow,
    ) -> None:
        self._repo = repository
        self._llm = llm
        self._settings = settings
        # Injected so tests can drive time expiry without sleeping.
        self._clock = clock

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    async def create_session(
        self,
        *,
        jd_text: str,
        resume_text: str,
        mode: EndMode,
        duration_minutes: int | None = None,
        question_limit: int | None = None,
        jd_material_id: str | None = None,
        resume_material_id: str | None = None,
        jd_material_title: str = "",
        resume_material_title: str = "",
        interview_format: InterviewFormat = InterviewFormat.PROJECT,
        question_bank: QuestionBankSnapshot | None = None,
    ) -> InterviewSession:
        """Create a session and generate its opening question.

        Question 1 is generated here, *before* the timer starts, so generation
        latency is not charged against the user's countdown (spec §4.2 starts
        the clock at playback, not at request time).
        """
        jd_text = jd_text.strip()
        resume_text = resume_text.strip()
        if not jd_text:
            raise InvalidRequestError("岗位 JD 不能为空。", details={"field": "jd_text"})
        if not resume_text:
            raise InvalidRequestError("简历内容不能为空。", details={"field": "resume_text"})

        duration_minutes, question_limit = self._validate_end_mode(
            mode, duration_minutes, question_limit
        )

        session = InterviewSession(
            jd_text=jd_text,
            resume_text=resume_text,
            mode=mode,
            duration_minutes=duration_minutes,
            question_limit=question_limit,
            jd_material_id=jd_material_id,
            resume_material_id=resume_material_id,
            jd_material_title=jd_material_title,
            resume_material_title=resume_material_title,
            interview_format=interview_format, question_bank=question_bank,
        )
        self._repo.add(session)

        # Persisted before generation, so a failure leaves a recoverable
        # session rather than losing the user's JD and resume.
        # No follow-up possible on the opening question.
        session.material_match = await MaterialMatchingStep(
            self._llm, model=self._settings.llm_model,
            offline=self._settings.llm_provider == "echo",
        ).analyze(jd_text=jd_text, resume_text=resume_text)
        self._repo.save(session)
        await self._generate_question(session, allow_followup=False)
        self._repo.save(session)
        return session

    def get_session(self, session_id: str) -> InterviewSession:
        session = self._repo.get(session_id)
        if session is None:
            raise NotFoundError(
                "面试会话不存在或已过期。", details={"session_id": session_id}
            )
        if self._refresh_expiry(session):
            self._repo.save(session)
        return session

    def list_recent_sessions(self, *, limit: int, offset: int = 0) -> list[InterviewSession]:
        """Return recent sessions while bringing timer state up to date."""
        sessions = self._repo.list_recent(limit=limit, offset=offset)
        for session in sessions:
            if self._refresh_expiry(session):
                self._repo.save(session)
        return sessions

    def start(
        self, session_id: str, *, client_started_at: datetime | None = None
    ) -> InterviewSession:
        """Start the countdown.

        The client reports when question 1 *actually began playing*, which is
        earlier than this request arrives and later than the session was
        created. Either extreme is wrong: trusting the server's clock bills
        network latency and audio warm-up to the user, and trusting the client
        blindly lets a skewed clock hand out unlimited time. So the value is
        clamped into a sane window around server time, and every later expiry
        decision uses the server clock.
        """
        session = self.get_session(session_id)
        if session.status != SessionStatus.CREATED:
            raise ConflictError(
                "面试已经开始过了。", details={"status": session.status.value}
            )

        now = self._clock()
        started_at = self._clamp_client_time(client_started_at, now=now)
        session.started_at = started_at
        session.status = SessionStatus.IN_PROGRESS

        if session.mode == EndMode.BY_TIME and session.duration_minutes:
            session.expires_at, session.overrun_deadline = InterviewSession.compute_expiry(
                started_at,
                session.duration_minutes,
                self._settings.overrun_grace_seconds,
            )

        self._repo.save(session)
        return session

    def end_early(self, session_id: str) -> InterviewSession:
        """User pressed 结束面试.

        Per spec §4.2 this always succeeds: a session with at least one answer
        still yields a report, and one with none produces the explicit
        "insufficient material" result rather than an error.
        """
        session = self.get_session(session_id)
        if session.is_finished:
            return session
        self._finish(session, EndReason.USER_ENDED)
        self._repo.save(session)
        return session

    # ------------------------------------------------------------------
    # Answering
    # ------------------------------------------------------------------

    async def submit_answer(
        self, session_id: str, *, question_id: str, answer_text: str
    ) -> AnswerOutcome:
        """Record the user's confirmed answer and line up the next question.

        ``answer_text`` is the post-edit transcript. It is stored verbatim and
        is what the report quotes — a draft must never reach the report, so
        the client only calls this after the user confirms.
        """
        session = self.get_session(session_id)
        if session.is_finished:
            raise ConflictError("面试已经结束，无法继续作答。")

        pending = session.pending_question
        if pending is None:
            raise ConflictError(
                "当前没有待回答的问题。",
                details={"hint": "call_next_question"},
            )
        if pending.id != question_id:
            raise ConflictError(
                "提交的问题与当前待答问题不一致。",
                details={"expected": pending.id, "received": question_id},
            )

        answer_text = answer_text.strip()
        if not answer_text:
            raise InvalidRequestError("回答内容不能为空。", details={"field": "answer_text"})

        pending.answer_text = answer_text
        pending.answered_at = self._clock()

        # Persist the answer *before* any generation call. If the LLM then
        # fails, the user's work is already safe and a retry resumes cleanly
        # (spec §F3: 失败时可重试当前步骤，不丢失已提交回答).
        self._repo.save(session)

        if self._should_finish(session):
            self._finish(session, self._finish_reason(session))
            self._repo.save(session)
            return AnswerOutcome(session=session, finished=True, next_question=None)

        try:
            question = await self._generate_question(
                session, allow_followup=self._followup_allowed(session)
            )
        except UpstreamError:
            # Answer is already saved; surface the failure so the client can
            # offer a retry via generate_next_question().
            logger.warning(
                "Next-question generation failed; answer preserved",
                extra={"session_id": session.id},
            )
            raise

        self._repo.save(session)
        return AnswerOutcome(session=session, finished=False, next_question=question)

    async def generate_next_question(self, session_id: str) -> Question:
        """Produce the next question, or regenerate the pending one.

        Serves two cases with one code path:

        * the previous generation failed and the client is retrying;
        * the client lost the response and is re-asking.

        Regenerating a pending question replaces its text in place, so the
        question counter does not drift.
        """
        session = self.get_session(session_id)
        if session.is_finished:
            raise ConflictError("面试已经结束，无法继续出题。")
        if self._should_finish(session):
            self._finish(session, self._finish_reason(session))
            self._repo.save(session)
            raise ConflictError("面试已达到结束条件，不再出题。")

        pending = session.pending_question
        if pending is not None:
            # Regenerate in place rather than appending a duplicate.
            session.questions.remove(pending)

        question = await self._generate_question(
            session, allow_followup=self._followup_allowed(session)
        )
        self._repo.save(session)
        return question

    # ------------------------------------------------------------------
    # End conditions
    # ------------------------------------------------------------------

    def _should_finish(self, session: InterviewSession) -> bool:
        return should_finish(session, now=self._clock())

    def _finish_reason(self, session: InterviewSession) -> EndReason:
        return finish_reason(session)

    def _finish(self, session: InterviewSession, reason: EndReason) -> None:
        session.status = SessionStatus.FINISHED
        session.end_reason = reason
        session.ended_at = self._clock()

    def _refresh_expiry(self, session: InterviewSession) -> bool:
        """Move IN_PROGRESS -> EXPIRING once the countdown lapses.

        Returns True when state changed, so callers know to persist. Without
        this the client would keep offering "next question" UI past the
        deadline while the server silently refused.
        """
        if session.status != SessionStatus.IN_PROGRESS:
            return False
        if session.has_time_expired(now=self._clock()):
            session.status = SessionStatus.EXPIRING
            return True
        return False

    # ------------------------------------------------------------------
    # Generation helpers
    # ------------------------------------------------------------------

    def _followup_allowed(self, session: InterviewSession) -> bool:
        """Whether another follow-up is still within the per-topic cap.

        Follow-ups count toward the question total (spec §4.2), so without a
        cap the model can blow past the budget the user chose. The decision is
        passed into the prompt rather than the model's output being overridden
        afterwards, so the instruction and the result cannot disagree.
        """
        return followup_allowed(
            session, max_per_question=self._settings.max_followups_per_question
        )

    @staticmethod
    def _followup_parent_id(session: InterviewSession) -> str | None:
        """The main question a new follow-up would attach to."""
        return followup_parent_id(session)

    async def _generate_question(
        self, session: InterviewSession, *, allow_followup: bool
    ) -> Question:
        if session.interview_format == InterviewFormat.PRESSURE:
            allow_followup = False
        category = question_category(session)
        references = retrieve_references(session)
        request = build_question_request(
            session,
            model=self._settings.llm_model,
            allow_followup=allow_followup,
        )
        try:
            if self._settings.llm_provider == "echo" and category == "technical":
                result = GenerationResult(data=build_fallback_question(session, allow_followup=allow_followup), model="echo-technical")
            else:
                result = await self._llm.generate_structured(request)
        except LLMError as exc:
            if self._settings.llm_provider == "deepseek" and exc.retryable:
                logger.warning(
                    "DeepSeek question generation failed; using grounded fallback. session_id=%s",
                    session.id,
                )
                result = GenerationResult(
                    data=build_fallback_question(session, allow_followup=allow_followup),
                    model="local-question-fallback",
                )
            else:
                raise UpstreamError(
                    "生成问题时模型调用失败，请重试。已提交的回答不会丢失。",
                    details={"retryable": exc.retryable},
                ) from exc

        if result.refused:
            # Not retryable with the same prompt — the material tripped a
            # safety classifier, so retrying would fail identically.
            raise UpstreamError(
                "模型基于安全策略拒绝生成问题。请检查岗位 JD 或简历中是否包含敏感内容。",
                details={"retryable": False},
            )

        text = str(result.data.get("question") or "").strip()
        if not text:
            raise UpstreamError("模型没有返回有效的问题，请重试。")

        # Clamped rather than trusted: if the model marks a follow-up when the
        # cap was already spent, recording it as a main question keeps the
        # parent links and the UI badge consistent with the stated rules.
        is_followup = allow_followup and bool(result.data.get("is_followup"))
        parent_id = self._followup_parent_id(session) if is_followup else None
        target = question_target(session, is_followup=is_followup)
        jd_point = str(result.data.get("focus_jd_point") or "").strip()
        resume_point = str(result.data.get("focus_resume_point") or "").strip()
        if target is not None:
            jd_point = target.jd_requirement
            if not any(is_source_excerpt(resume_point, quote) for quote in target.resume_evidence):
                resume_point = target.resume_evidence[0] if target.resume_evidence else ""

        question = Question(
            category=category,
            reference_document_ids=list(dict.fromkeys(r.document_id for r in references)),
            reference_chunk_ids=[r.chunk_id for r in references],
            # Display index counts follow-ups, matching spec §4.2.
            index=session.question_count + 1,
            text=text,
            is_followup=is_followup,
            parent_question_id=parent_id,
            focus_jd_point=jd_point,
            focus_resume_point=resume_point,
            requirement_id=target.id if target else "",
            rationale=str(result.data.get("rationale") or "").strip(),
            asked_at=self._clock(),
        )
        session.questions.append(question)
        return question

    # ------------------------------------------------------------------
    # Validation
    # ------------------------------------------------------------------

    @staticmethod
    def _validate_end_mode(
        mode: EndMode,
        duration_minutes: int | None,
        question_limit: int | None,
    ) -> tuple[int | None, int | None]:
        """Spec §4.1: the two modes are mutually exclusive and preset-bound."""
        if mode == EndMode.BY_TIME:
            if question_limit is not None:
                raise InvalidRequestError("按时间模式下不能同时设置题数。")
            value = duration_minutes or DEFAULT_DURATION_MINUTES
            if value not in ALLOWED_DURATIONS_MINUTES:
                raise InvalidRequestError(
                    f"时长只能是 {list(ALLOWED_DURATIONS_MINUTES)} 分钟。",
                    details={"field": "duration_minutes"},
                )
            return value, None

        if duration_minutes is not None:
            raise InvalidRequestError("按题数模式下不能同时设置时长。")
        value = question_limit or DEFAULT_QUESTION_COUNT
        if value not in ALLOWED_QUESTION_COUNTS:
            raise InvalidRequestError(
                f"题数只能是 {list(ALLOWED_QUESTION_COUNTS)} 题。",
                details={"field": "question_limit"},
            )
        return None, value

    def _clamp_client_time(self, client_started_at: datetime | None, *, now: datetime) -> datetime:
        if client_started_at is None:
            return now
        if client_started_at.tzinfo is None:
            client_started_at = client_started_at.replace(tzinfo=now.tzinfo)
        earliest = now - timedelta(seconds=self._settings.clock_skew_tolerance_seconds)
        # Never in the future, never further back than the skew tolerance.
        return min(max(client_started_at, earliest), now)
