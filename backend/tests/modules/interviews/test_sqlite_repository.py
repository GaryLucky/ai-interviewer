from __future__ import annotations

from app.modules.interviews.domain.entities.interview import (
    EndMode,
    InterviewSession,
    Question,
)
from app.modules.interviews.infrastructure.repositories.sqlite import (
    SQLiteInterviewRepository,
)


def _repository(path, *, ttl_seconds: float = 60) -> SQLiteInterviewRepository:
    return SQLiteInterviewRepository(
        database_path=path,
        ttl_seconds=ttl_seconds,
        history_ttl_seconds=3600,
    )


def test_session_survives_sqlite_repository_restart(tmp_path) -> None:
    path = tmp_path / "sessions.sqlite3"
    session = InterviewSession(
        jd_text="Backend Engineer",
        resume_text="Python and PostgreSQL",
        mode=EndMode.BY_QUESTION_COUNT,
        question_limit=3,
        questions=[Question(index=1, text="Describe your persistence design")],
    )

    first = _repository(path)
    first.add(session)
    first.close()

    second = _repository(path)
    try:
        assert second.get(session.id) == session
        assert second.list_recent(limit=10)[0].id == session.id
    finally:
        second.close()


def test_expired_sqlite_sessions_are_invisible_and_sweepable(tmp_path) -> None:
    repository = _repository(tmp_path / "expired.sqlite3", ttl_seconds=-1)
    session = InterviewSession(
        jd_text="Backend Engineer",
        resume_text="Python",
        mode=EndMode.BY_QUESTION_COUNT,
        question_limit=3,
    )
    try:
        repository.add(session)
        assert repository.get(session.id) is None
        assert repository.sweep() == 1
    finally:
        repository.close()
