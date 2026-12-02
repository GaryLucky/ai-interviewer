"""HTTP surface for the interview session.

Thin by design: decode, call the service, encode. Every rule lives in
:mod:`app.modules.interviews.application.interview_service` so it stays testable without a client.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status

from app.interfaces.http.dependencies import get_settings_dep
from app.core.config import Settings
from app.modules.interviews.interfaces.http.dependencies import get_interview_service, get_create_interview
from app.modules.interviews.domain.entities.interview import (
    ALLOWED_DURATIONS_MINUTES,
    ALLOWED_QUESTION_COUNTS,
    DEFAULT_DURATION_MINUTES,
    DEFAULT_QUESTION_COUNT,
    EndMode,
    InterviewSession,
)
from app.modules.interviews.interfaces.http.schemas import (
    AnswerOutcomeView,
    CreateSessionRequest,
    SessionHistoryPage,
    SessionView,
    StartRequest,
    SubmitAnswerRequest,
    build_session_view,
    build_history_item,
)
from app.modules.interviews.application.interview_service import InterviewService
from app.modules.interviews.application.create_interview import CreateInterview

__all__ = ["router"]

router = APIRouter(prefix="/interviews", tags=["interviews"])


def _view(session: InterviewSession, settings: Settings) -> SessionView:
    return build_session_view(session, settings=settings)


@router.post("", response_model=SessionView, status_code=status.HTTP_201_CREATED)
async def create_session(
    payload: CreateSessionRequest,
    use_case: CreateInterview = Depends(get_create_interview),
    settings: Settings = Depends(get_settings_dep),
) -> SessionView:
    """Create an interview using source-checked material snapshots."""
    session = await use_case.execute(**payload.model_dump())
    return _view(session, settings)


@router.get("/history", response_model=SessionHistoryPage)
async def list_history(
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    service: InterviewService = Depends(get_interview_service),
) -> SessionHistoryPage:
    """Recent resumable interviews and finished report history."""
    sessions = service.list_recent_sessions(limit=limit + 1, offset=offset)
    has_more = len(sessions) > limit
    visible = sessions[:limit]
    return SessionHistoryPage(
        items=[build_history_item(session) for session in visible],
        has_more=has_more,
        next_offset=offset + limit if has_more else None,
    )


@router.get("/{session_id}", response_model=SessionView)
async def get_session(
    session_id: str,
    service: InterviewService = Depends(get_interview_service),
    settings: Settings = Depends(get_settings_dep),
) -> SessionView:
    """Full session state. Used to resume after a reload."""
    return _view(service.get_session(session_id), settings)


@router.post("/{session_id}/start", response_model=SessionView)
async def start_session(
    session_id: str,
    payload: StartRequest,
    service: InterviewService = Depends(get_interview_service),
    settings: Settings = Depends(get_settings_dep),
) -> SessionView:
    """Start the countdown. Call this when question 1 begins playing."""
    session = service.start(session_id, client_started_at=payload.client_started_at)
    return _view(session, settings)


@router.post("/{session_id}/answers", response_model=AnswerOutcomeView)
async def submit_answer(
    session_id: str,
    payload: SubmitAnswerRequest,
    service: InterviewService = Depends(get_interview_service),
    settings: Settings = Depends(get_settings_dep),
) -> AnswerOutcomeView:
    """Submit the confirmed answer to the pending question.

    On success either ``finished`` is true, or ``next_question`` holds the
    next question. If generation of that next question fails, the answer is
    already saved and this returns 502 — the client retries via
    ``POST /{id}/next-question`` without losing anything.
    """
    outcome = await service.submit_answer(
        session_id,
        question_id=payload.question_id,
        answer_text=payload.answer_text,
    )
    return AnswerOutcomeView(
        session=_view(outcome.session, settings),
        finished=outcome.finished,
        next_question=outcome.next_question,
    )


@router.post("/{session_id}/next-question", response_model=SessionView)
async def next_question(
    session_id: str,
    service: InterviewService = Depends(get_interview_service),
    settings: Settings = Depends(get_settings_dep),
) -> SessionView:
    """Generate the next question, or regenerate a pending one.

    Doubles as the retry path after a failed generation.
    """
    await service.generate_next_question(session_id)
    return _view(service.get_session(session_id), settings)


@router.post("/{session_id}/end", response_model=SessionView)
async def end_session(
    session_id: str,
    service: InterviewService = Depends(get_interview_service),
    settings: Settings = Depends(get_settings_dep),
) -> SessionView:
    """End the interview early. Always succeeds (spec §4.2)."""
    return _view(service.end_early(session_id), settings)


@router.get("/meta/end-modes", tags=["interviews"])
async def end_modes() -> dict:
    """Preset values, so the client does not duplicate spec constants."""
    return {
        "modes": [
            {
                "mode": EndMode.BY_TIME.value,
                "label": "按时间",
                "options": list(ALLOWED_DURATIONS_MINUTES),
                "default": DEFAULT_DURATION_MINUTES,
                "unit": "minutes",
            },
            {
                "mode": EndMode.BY_QUESTION_COUNT.value,
                "label": "按题数",
                "options": list(ALLOWED_QUESTION_COUNTS),
                "default": DEFAULT_QUESTION_COUNT,
                "unit": "questions",
            },
        ]
    }
