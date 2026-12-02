"""Interview state machine tests.

Mapped to the requirements doc's acceptance table (§7) — each test names the
scenario it covers.
"""

from __future__ import annotations

from datetime import timedelta

import pytest

from app.core.config import Settings
from app.core.exceptions import (
    ConflictError,
    InvalidRequestError,
    NotFoundError,
    UpstreamError,
)
from app.modules.interviews.application.interview_service import InterviewService
from app.modules.interviews.domain.entities.interview import EndMode, EndReason, SessionStatus
from app.modules.interviews.infrastructure.repositories.sqlite import SQLiteInterviewRepository
from app.application.ports.llm import GenerationResult, LLMError
from app.infrastructure.ai.echo_provider import EchoProvider
from tests.conftest import JD_TEXT, RESUME_TEXT, FakeClock

LONG_ANSWER = (
    "æˆ‘åœ¨ä¸Šä¸€å®¶å…¬å¸è´Ÿè´£è®¢å•ç³»ç»Ÿçš„å¾®æœåŠ¡æ‹†åˆ†ï¼ŒæŠŠå•ä½“æ‹†æˆ 6 ä¸ªæœåŠ¡ï¼Œ"
    "è‡ªå·±ä¸»å¯¼äº†è®¢å•å’Œæ”¯ä»˜ä¸¤ä¸ªæ¨¡å—ï¼ŒæŽ¥å£è¶…æ—¶çŽ‡ä»Ž 3% é™åˆ° 0.2%ã€‚"
)
#: Under EchoProvider's vagueness threshold, so it triggers a follow-up.
SHORT_ANSWER = "æˆ‘åšè¿‡è¿™ä¸ªã€‚"


class FailingProvider:
    """Simulates an upstream LLM outage."""

    name = "failing"

    async def generate_structured(self, request):  # noqa: ANN001, ANN201
        raise LLMError("simulated outage", retryable=True)

    async def aclose(self) -> None:
        return None


class CountingProvider:
    """Wraps a provider and records every request it receives."""

    def __init__(self, inner: EchoProvider) -> None:
        self._inner = inner
        self.requests = []

    name = "counting"

    async def generate_structured(self, request):  # noqa: ANN001, ANN201
        self.requests.append(request)
        return await self._inner.generate_structured(request)

    async def aclose(self) -> None:
        return None


async def _create(service: InterviewService, **overrides):
    payload = {
        "jd_text": JD_TEXT,
        "resume_text": RESUME_TEXT,
        "mode": EndMode.BY_QUESTION_COUNT,
        "question_limit": 3,
    }
    payload.update(overrides)
    return await service.create_session(**payload)


async def _answer(service: InterviewService, session_id: str, text: str = LONG_ANSWER):
    session = service.get_session(session_id)
    pending = session.pending_question
    assert pending is not None, "expected a question awaiting an answer"
    return await service.submit_answer(session_id, question_id=pending.id, answer_text=text)


# ----------------------------------------------------------------------
# §7 "上传简历并粘贴 JD，选择 3 题"
# ----------------------------------------------------------------------


async def test_question_count_mode_finishes_after_the_last_answer(service: InterviewService) -> None:
    session = await _create(service)
    service.start(session.id)

    outcome = None
    for _ in range(3):
        outcome = await _answer(service, session.id)

    assert outcome is not None
    assert outcome.finished is True
    assert outcome.next_question is None

    finished = service.get_session(session.id)
    assert finished.status == SessionStatus.FINISHED
    assert finished.end_reason == EndReason.QUESTION_LIMIT
    assert finished.answered_count == 3


async def test_first_question_is_asked_before_the_clock_starts(service: InterviewService) -> None:
    """Question 1 exists at creation, so its generation is not billed to the user."""
    session = await _create(service, mode=EndMode.BY_TIME, duration_minutes=5, question_limit=None)

    assert session.current_question is not None
    assert session.status == SessionStatus.CREATED
    assert session.started_at is None


# ----------------------------------------------------------------------
# §4.2 follow-ups count as questions, and are capped
# ----------------------------------------------------------------------


async def test_followup_counts_toward_the_question_total(service: InterviewService) -> None:
    session = await _create(service)
    service.start(session.id)

    await _answer(service, session.id, SHORT_ANSWER)

    after = service.get_session(session.id)
    assert after.question_count == 2, "the follow-up must be counted as a question"
    assert after.current_question is not None
    assert after.current_question.is_followup is True
    assert after.current_question.parent_question_id == after.questions[0].id


async def test_followups_are_capped_per_main_question(service: InterviewService) -> None:
    """Without a cap the model can overshoot the budget the user chose."""
    session = await _create(service, question_limit=8)
    service.start(session.id)

    await _answer(service, session.id, SHORT_ANSWER)  # -> follow-up (1)
    await _answer(service, session.id, SHORT_ANSWER)  # -> must NOT follow up again

    after = service.get_session(session.id)
    assert after.question_count == 3
    assert after.current_question is not None
    assert after.current_question.is_followup is False


# ----------------------------------------------------------------------
# Â§7 "é€‰æ‹© 5 åˆ†é’Ÿæ¨¡å¼"
# ----------------------------------------------------------------------


async def test_time_mode_stops_asking_new_questions_once_expired(
    service: InterviewService, clock: FakeClock
) -> None:
    session = await _create(service, mode=EndMode.BY_TIME, duration_minutes=5, question_limit=None)
    service.start(session.id)

    clock.advance(minutes=5, seconds=1)
    expiring = service.get_session(session.id)
    assert expiring.status == SessionStatus.EXPIRING

    # The in-flight answer is still accepted rather than cut off.
    outcome = await _answer(service, session.id)
    assert outcome.finished is True
    assert outcome.next_question is None, "no new question may be asked after expiry"

    finished = service.get_session(session.id)
    assert finished.end_reason == EndReason.TIME_LIMIT


async def test_answer_is_accepted_inside_the_overrun_grace(
    service: InterviewService, clock: FakeClock
) -> None:
    """Spec Â§4.2: æœ€é•¿å†å»¶é•¿ 60 ç§’ â€” the grace window is usable, not just decorative."""
    session = await _create(service, mode=EndMode.BY_TIME, duration_minutes=5, question_limit=None)
    started = service.start(session.id)
    assert started.overrun_deadline is not None

    clock.advance(minutes=5, seconds=30)  # expired, still inside the grace window
    outcome = await _answer(service, session.id)
    assert outcome.finished is True


async def test_overrun_deadline_forces_finish(service: InterviewService, clock: FakeClock) -> None:
    session = await _create(service, mode=EndMode.BY_TIME, duration_minutes=5, question_limit=None)
    started = service.start(session.id)
    assert started.overrun_deadline is not None

    clock.advance(minutes=5, seconds=61)
    # A pending answer may still land, but no further question is generated.
    await _answer(service, session.id)
    assert service.get_session(session.id).status == SessionStatus.FINISHED


async def test_expiry_is_derived_from_the_reported_playback_start(
    service: InterviewService, clock: FakeClock
) -> None:
    session = await _create(service, mode=EndMode.BY_TIME, duration_minutes=5, question_limit=None)
    started = service.start(session.id)
    assert started.expires_at == started.started_at + timedelta(minutes=5)


async def test_start_clamps_a_future_client_timestamp(
    service: InterviewService, clock: FakeClock
) -> None:
    """A skewed client clock must not be able to grant unlimited time."""
    session = await _create(service, mode=EndMode.BY_TIME, duration_minutes=5, question_limit=None)
    started = service.start(session.id, client_started_at=clock.now + timedelta(hours=5))
    assert started.started_at <= clock.now


async def test_start_clamps_an_ancient_client_timestamp(
    service: InterviewService, clock: FakeClock, settings: Settings
) -> None:
    """...nor to expire the interview instantly."""
    session = await _create(service, mode=EndMode.BY_TIME, duration_minutes=5, question_limit=None)
    started = service.start(session.id, client_started_at=clock.now - timedelta(days=3))

    assert started.started_at is not None
    earliest = clock.now - timedelta(seconds=settings.clock_skew_tolerance_seconds)
    assert started.started_at >= earliest


# ----------------------------------------------------------------------
# §F2 personalisation / §7 "简历中有与 JD 对应的项目"
# ----------------------------------------------------------------------


async def test_question_requests_carry_the_jd_and_resume(
    service: InterviewService, repository: SQLiteInterviewRepository
) -> None:
    """Questions must be grounded in the user's material, not generic."""
    session = await _create(service)
    service.start(session.id)
    await _answer(service, session.id)

    stored = repository.get(session.id)
    assert stored is not None
    from app.modules.interviews.application.prompts import build_report_request, build_system_prompt

    system = build_system_prompt(jd_text=stored.jd_text, resume_text=stored.resume_text)
    assert JD_TEXT.strip() in system
    assert RESUME_TEXT.strip() in system

    # Same stable prefix for every call type => one cached prefix per session.
    report_system = build_report_request(stored, model="test-model").system
    assert report_system == system


async def test_every_question_reports_its_focus_points(service: InterviewService) -> None:
    """Populated focus fields are what let a reviewer check grounding."""
    session = await _create(service)
    service.start(session.id)
    for _ in range(2):
        await _answer(service, session.id)

    for question in service.get_session(session.id).questions:
        assert question.focus_jd_point
        assert question.requirement_id
        # Offline mode cannot claim a semantic match. Missing evidence must
        # remain empty rather than filling the focus panel with canned text.
        assert question.focus_resume_point == ""


async def test_the_per_call_instruction_never_enters_the_cached_prefix(
    settings: Settings, clock: FakeClock, repository: SQLiteInterviewRepository
) -> None:
    """Volatile text after the cache breakpoint is what keeps caching effective."""
    provider = CountingProvider(EchoProvider())
    service = InterviewService(
        repository=repository, llm=provider, settings=settings, clock=clock
    )
    session = await _create(service)
    service.start(session.id)
    await _answer(service, session.id)

    systems = {request.system for request in provider.requests}
    assert len(systems) == 1, "all calls in a session must share one stable prefix"
    assert all(request.task for request in provider.requests), "tasks must be non-empty"
    # The varying instruction lives in `task`, never in the cached `system`.
    assert "è¯·æå‡ºä¸‹ä¸€é“é¢˜" not in next(iter(systems))


# ----------------------------------------------------------------------
# §7 "AI 请求失败"
# ----------------------------------------------------------------------


async def test_failed_generation_preserves_the_submitted_answer(
    service: InterviewService,
    repository: SQLiteInterviewRepository,
    settings: Settings,
    clock: FakeClock,
) -> None:
    session = await _create(service)
    service.start(session.id)
    pending = service.get_session(session.id).pending_question
    assert pending is not None

    broken = InterviewService(
        repository=repository, llm=FailingProvider(), settings=settings, clock=clock
    )
    with pytest.raises(UpstreamError):
        await broken.submit_answer(session.id, question_id=pending.id, answer_text=LONG_ANSWER)

    # The answer survived the failure...
    survivor = service.get_session(session.id)
    assert survivor.questions[0].answer_text == LONG_ANSWER
    assert survivor.pending_question is None, "no question was generated, so none is pending"

    # ...and retrying resumes cleanly without duplicating the question.
    question = await service.generate_next_question(session.id)
    assert question.index == 2
    assert question.is_answered is False
    assert service.get_session(session.id).question_count == 2


async def test_deepseek_outage_uses_grounded_question_and_keeps_interview_running(
    repository: SQLiteInterviewRepository, clock: FakeClock
) -> None:
    settings = Settings(_env_file=None, llm_provider="deepseek", llm_api_key="test-key")
    service = InterviewService(
        repository=repository, llm=FailingProvider(), settings=settings, clock=clock
    )
    session = await _create(service)
    first = session.questions[0]
    assert first.text
    assert first.focus_jd_point in JD_TEXT
    assert first.focus_resume_point in RESUME_TEXT
    assert "备用问题" in first.rationale

    service.start(session.id)
    outcome = await _answer(service, session.id, LONG_ANSWER)
    assert outcome.next_question is not None
    assert outcome.next_question.index == 2
    assert outcome.next_question.focus_jd_point in JD_TEXT


async def test_regenerating_a_pending_question_does_not_drift_the_counter(
    service: InterviewService,
) -> None:
    session = await _create(service)
    service.start(session.id)

    first = service.get_session(session.id).current_question
    assert first is not None
    regenerated = await service.generate_next_question(session.id)

    after = service.get_session(session.id)
    assert after.question_count == 1, "regeneration replaces in place"
    assert after.current_question is not None
    assert after.current_question.index == 1
    assert regenerated.index == 1


# ----------------------------------------------------------------------
# Â§7 "ç”¨æˆ·æå‰ç»“æŸ"
# ----------------------------------------------------------------------


async def test_ending_early_after_an_answer_still_finishes(service: InterviewService) -> None:
    session = await _create(service, question_limit=8)
    service.start(session.id)
    await _answer(service, session.id)

    ended = service.end_early(session.id)
    assert ended.status == SessionStatus.FINISHED
    assert ended.end_reason == EndReason.USER_ENDED
    assert ended.answered_count == 1


async def test_ending_early_without_answers_still_finishes(service: InterviewService) -> None:
    """The report service turns this into the explicit "insufficient" result."""
    session = await _create(service, question_limit=8)
    service.start(session.id)

    ended = service.end_early(session.id)
    assert ended.status == SessionStatus.FINISHED
    assert ended.answered_count == 0


# ----------------------------------------------------------------------
# Guard rails
# ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("mode", "duration_minutes", "question_limit"),
    [
        (EndMode.BY_TIME, 7, None),  # not a preset
        (EndMode.BY_QUESTION_COUNT, None, 4),  # not a preset
    ],
)
async def test_rejects_values_outside_the_presets(
    service: InterviewService, mode: EndMode, duration_minutes: int | None, question_limit: int | None
) -> None:
    with pytest.raises(InvalidRequestError):
        await _create(
            service,
            mode=mode,
            duration_minutes=duration_minutes,
            question_limit=question_limit,
        )


async def test_rejects_both_end_modes_at_once(service: InterviewService) -> None:
    """Spec Â§4.1: ä¸¤ç§æ¨¡å¼åªèƒ½é€‰ä¸€ç§."""
    with pytest.raises(InvalidRequestError):
        await _create(service, mode=EndMode.BY_TIME, duration_minutes=5, question_limit=3)


async def test_rejects_blank_material(service: InterviewService) -> None:
    with pytest.raises(InvalidRequestError):
        await service.create_session(
            jd_text="   ",
            resume_text=RESUME_TEXT,
            mode=EndMode.BY_QUESTION_COUNT,
            question_limit=3,
        )


async def test_unknown_session_is_not_found(service: InterviewService) -> None:
    with pytest.raises(NotFoundError):
        service.get_session("does-not-exist")


async def test_cannot_answer_the_same_question_twice(service: InterviewService) -> None:
    session = await _create(service)
    service.start(session.id)
    pending = service.get_session(session.id).pending_question
    assert pending is not None

    await service.submit_answer(session.id, question_id=pending.id, answer_text=LONG_ANSWER)
    with pytest.raises(ConflictError):
        await service.submit_answer(session.id, question_id=pending.id, answer_text=LONG_ANSWER)


async def test_rejects_a_stale_question_id(service: InterviewService) -> None:
    session = await _create(service)
    service.start(session.id)
    with pytest.raises(ConflictError):
        await service.submit_answer(session.id, question_id="stale-id", answer_text=LONG_ANSWER)


async def test_rejects_a_blank_answer(service: InterviewService) -> None:
    session = await _create(service)
    service.start(session.id)
    with pytest.raises(InvalidRequestError):
        await _answer(service, session.id, "   ")


async def test_cannot_start_twice(service: InterviewService) -> None:
    session = await _create(service)
    service.start(session.id)
    with pytest.raises(ConflictError):
        service.start(session.id)


async def test_cannot_generate_a_question_after_finishing(service: InterviewService) -> None:
    session = await _create(service)
    service.start(session.id)
    for _ in range(3):
        await _answer(service, session.id)

    with pytest.raises(ConflictError):
        await service.generate_next_question(session.id)

