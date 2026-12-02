"""Interview report tests — spec §F4 and §7 "转写有错字"."""

from __future__ import annotations

import pytest

from app.core.config import Settings
from app.core.exceptions import ConflictError, NotFoundError, UpstreamError
from app.modules.interviews.application.interview_service import InterviewService
from app.modules.interviews.domain.entities.interview import EndMode
from app.modules.interviews.infrastructure.repositories.sqlite import SQLiteInterviewRepository
from app.modules.interviews.application.report_service import INSUFFICIENT_REASON, ReportService
from app.application.ports.llm import GenerationResult, LLMError
from app.infrastructure.ai.echo_provider import EchoProvider
from tests.conftest import JD_TEXT, RESUME_TEXT, FakeClock

#: Deliberately contains a "corrected transcript" — the report must quote the
#: user's fix, not the original draft.
EDITED_ANSWER = "æˆ‘è´Ÿè´£è®¢å•ç³»ç»Ÿçš„æ‹†åˆ†ï¼ŒæŠŠ P99 å»¶è¿Ÿä»Ž 800ms é™åˆ°äº† 120msã€‚"


class RefusingProvider:
    name = "refusing"

    async def generate_structured(self, request):  # noqa: ANN001, ANN201
        return GenerationResult(data={}, model="refusing", refused=True)

    async def aclose(self) -> None:
        return None


class BrokenProvider:
    name = "broken"

    async def generate_structured(self, request):  # noqa: ANN001, ANN201
        raise LLMError("simulated outage", retryable=True)

    async def aclose(self) -> None:
        return None


def _report_service(
    repository: SQLiteInterviewRepository, settings: Settings, llm=None
) -> ReportService:
    return ReportService(repository=repository, llm=llm or EchoProvider(), settings=settings)


async def _answered_session(
    service: InterviewService, *, limit: int = 3, answer: str = EDITED_ANSWER
):
    session = await service.create_session(
        jd_text=JD_TEXT,
        resume_text=RESUME_TEXT,
        mode=EndMode.BY_QUESTION_COUNT,
        question_limit=limit,
    )
    service.start(session.id)
    for _ in range(limit):
        current = service.get_session(session.id)
        pending = current.pending_question
        assert pending is not None
        await service.submit_answer(session.id, question_id=pending.id, answer_text=answer)
    return service.get_session(session.id)


async def test_report_contains_all_five_required_sections(
    service: InterviewService, repository: SQLiteInterviewRepository, settings: Settings
) -> None:
    session = await _answered_session(service)
    report = await _report_service(repository, settings).get_or_generate(session.id)

    # Â§F4: å²—ä½åŒ¹é…ç‚¹ / å›žç­”äº®ç‚¹ / å¾…æ”¹è¿›ç‚¹ / è¡ŒåŠ¨å»ºè®® / é—®ç­”å›žé¡¾
    assert report.job_match_points
    assert report.answer_highlights
    assert report.improvements
    assert report.action_items
    assert report.qa_review
    assert report.insufficient_material is False


async def test_qa_review_quotes_the_confirmed_answer_verbatim(
    service: InterviewService, repository: SQLiteInterviewRepository, settings: Settings
) -> None:
    """Â§F4: the review lists ç”¨æˆ·ç¡®è®¤åŽçš„å›žç­”æ–‡å­— â€” the edited text, exactly."""
    session = await _answered_session(service, answer=EDITED_ANSWER)
    report = await _report_service(repository, settings).get_or_generate(session.id)

    assert len(report.qa_review) == session.answered_count
    for item in report.qa_review:
        assert item.answer == EDITED_ANSWER
        assert item.question


async def test_qa_review_marks_followups(
    service: InterviewService, repository: SQLiteInterviewRepository, settings: Settings
) -> None:
    session = await service.create_session(
        jd_text=JD_TEXT,
        resume_text=RESUME_TEXT,
        mode=EndMode.BY_QUESTION_COUNT,
        question_limit=3,
    )
    service.start(session.id)
    # First answer is short, so the interviewer follows up (echo's threshold).
    answers = ["æˆ‘åšè¿‡è¿™ä¸ªã€‚", EDITED_ANSWER, EDITED_ANSWER]
    for text in answers:
        current = service.get_session(session.id)
        pending = current.pending_question
        assert pending is not None
        await service.submit_answer(session.id, question_id=pending.id, answer_text=text)

    session = service.get_session(session.id)
    report = await _report_service(repository, settings).get_or_generate(session.id)

    assert any(item.is_followup for item in report.qa_review)
    # Indices are contiguous and 1-based so the UI can render "第 N 题".
    assert [item.index for item in report.qa_review] == list(
        range(1, len(report.qa_review) + 1)
    )
    assert session.question_count == len(report.qa_review)


async def test_unanswered_questions_are_omitted_from_the_review(
    service: InterviewService, repository: SQLiteInterviewRepository, settings: Settings
) -> None:
    """A trailing unanswered question has no confirmed text to list."""
    session = await service.create_session(
        jd_text=JD_TEXT,
        resume_text=RESUME_TEXT,
        mode=EndMode.BY_QUESTION_COUNT,
        question_limit=8,
    )
    service.start(session.id)
    pending = service.get_session(session.id).pending_question
    assert pending is not None
    await service.submit_answer(session.id, question_id=pending.id, answer_text=EDITED_ANSWER)
    service.end_early(session.id)

    ended = service.get_session(session.id)
    report = await _report_service(repository, settings).get_or_generate(session.id)

    assert len(report.qa_review) == ended.answered_count == 1


async def test_no_answers_yields_the_explicit_insufficient_result(
    service: InterviewService, repository: SQLiteInterviewRepository, settings: Settings
) -> None:
    """Â§4.2: æ²¡æœ‰å›žç­”æ—¶æ˜¾ç¤ºã€Œå°šæ— è¶³å¤Ÿå†…å®¹ç”Ÿæˆåé¦ˆã€."""
    session = await service.create_session(
        jd_text=JD_TEXT,
        resume_text=RESUME_TEXT,
        mode=EndMode.BY_QUESTION_COUNT,
        question_limit=5,
    )
    service.start(session.id)
    service.end_early(session.id)

    report = await _report_service(repository, settings).get_or_generate(session.id)

    assert report.insufficient_material is True
    assert report.insufficient_reason == INSUFFICIENT_REASON
    assert report.qa_review == []
    assert report.model == "none", "no model call should be made with nothing to analyse"


async def test_generation_is_idempotent(
    service: InterviewService, repository: SQLiteInterviewRepository, settings: Settings
) -> None:
    """A client retry must not produce a second, different report."""
    session = await _answered_session(service)
    reports = _report_service(repository, settings)

    first = await reports.get_or_generate(session.id)
    second = await reports.get_or_generate(session.id)

    assert second.cached is True
    assert second.generated_at == first.generated_at
    assert second.qa_review == first.qa_review


async def test_report_before_the_interview_ends_is_rejected(
    service: InterviewService, repository: SQLiteInterviewRepository, settings: Settings
) -> None:
    session = await service.create_session(
        jd_text=JD_TEXT,
        resume_text=RESUME_TEXT,
        mode=EndMode.BY_QUESTION_COUNT,
        question_limit=3,
    )
    service.start(session.id)

    with pytest.raises(ConflictError):
        await _report_service(repository, settings).get_or_generate(session.id)


async def test_unknown_session_reports_not_found(
    repository: SQLiteInterviewRepository, settings: Settings
) -> None:
    with pytest.raises(NotFoundError):
        await _report_service(repository, settings).get_or_generate("nope")


async def test_upstream_failure_surfaces_as_retryable(
    service: InterviewService,
    repository: SQLiteInterviewRepository,
    settings: Settings,
) -> None:
    session = await _answered_session(service)
    with pytest.raises(UpstreamError):
        await _report_service(repository, settings, llm=BrokenProvider()).get_or_generate(
            session.id
        )
    # Nothing was stored, so a retry starts from a clean slate.
    assert repository.get(session.id).report is None


async def test_refusal_is_not_silently_turned_into_an_empty_report(
    service: InterviewService,
    repository: SQLiteInterviewRepository,
    settings: Settings,
) -> None:
    session = await _answered_session(service)
    with pytest.raises(UpstreamError):
        await _report_service(repository, settings, llm=RefusingProvider()).get_or_generate(
            session.id
        )

