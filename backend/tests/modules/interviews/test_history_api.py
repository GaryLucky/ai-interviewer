from __future__ import annotations

from datetime import timedelta

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.modules.interviews.domain.entities.interview import (
    EndMode,
    InterviewSession,
    Question,
    SessionStatus,
    utcnow,
)
from app.modules.interviews.infrastructure.repositories.sqlite import (
    SQLiteInterviewRepository,
)


def _settings(tmp_path) -> Settings:
    return Settings(
        _env_file=None,
        llm_provider="echo",
        stt_provider="disabled",
        tts_provider="browser",
        session_storage="sqlite",
        sqlite_database_path=str(tmp_path / "api.sqlite3"),
    )


def test_history_is_newest_first_paginated_and_does_not_expose_materials(tmp_path) -> None:
    app = create_app(_settings(tmp_path), use_config_file=False)
    older = InterviewSession(
        jd_text="Senior Python Engineer\nprivate job details",
        resume_text="private resume",
        mode=EndMode.BY_QUESTION_COUNT,
        question_limit=3,
        created_at=utcnow() - timedelta(hours=1),
    )
    newer = InterviewSession(
        jd_text="FastAPI Platform Engineer",
        resume_text="another private resume",
        mode=EndMode.BY_QUESTION_COUNT,
        question_limit=5,
    )

    with TestClient(app) as client:
        app.state.interview_repository.add(older)
        app.state.interview_repository.add(newer)

        first = client.get("/api/v1/interviews/history", params={"limit": 1}).json()
        assert first["items"][0]["id"] == newer.id
        assert first["has_more"] is True
        assert first["next_offset"] == 1
        assert "resume_text" not in first["items"][0]
        assert "jd_text" not in first["items"][0]

        second = client.get(
            "/api/v1/interviews/history", params={"limit": 1, "offset": 1}
        ).json()
        assert second["items"][0]["id"] == older.id
        assert second["items"][0]["jd_preview"].startswith("Senior Python Engineer")


def test_saved_pending_question_can_be_loaded_for_resume(tmp_path) -> None:
    app = create_app(_settings(tmp_path), use_config_file=False)
    session = InterviewSession(
        jd_text="Backend Engineer",
        resume_text="Python experience",
        mode=EndMode.BY_QUESTION_COUNT,
        question_limit=3,
        questions=[Question(index=1, text="Tell me about your API work")],
    )

    with TestClient(app) as client:
        app.state.interview_repository.add(session)
        response = client.get(f"/api/v1/interviews/{session.id}")

    assert response.status_code == 200
    payload = response.json()
    assert payload["current_question"]["id"] == session.questions[0].id
    assert payload["can_answer"] is True


def test_finished_history_uses_the_longer_retention_window(tmp_path) -> None:
    repository = SQLiteInterviewRepository(
        database_path=tmp_path / "retention.sqlite3",
        ttl_seconds=-1,
        history_ttl_seconds=60,
    )
    abandoned = InterviewSession(
        jd_text="A",
        resume_text="A",
        mode=EndMode.BY_QUESTION_COUNT,
        question_limit=3,
    )
    finished = InterviewSession(
        jd_text="B",
        resume_text="B",
        mode=EndMode.BY_QUESTION_COUNT,
        question_limit=3,
        status=SessionStatus.FINISHED,
        ended_at=utcnow(),
    )
    repository.add(abandoned)
    repository.add(finished)

    assert repository.get(abandoned.id) is None
    assert repository.get(finished.id) is not None


def test_finished_report_can_be_permanently_deleted(tmp_path) -> None:
    app = create_app(_settings(tmp_path), use_config_file=False)
    finished = InterviewSession(
        jd_text="Backend Engineer",
        resume_text="Python experience",
        mode=EndMode.BY_QUESTION_COUNT,
        question_limit=3,
        status=SessionStatus.FINISHED,
        ended_at=utcnow(),
    )

    with TestClient(app) as client:
        app.state.interview_repository.add(finished)
        deleted = client.delete(f"/api/v1/interviews/{finished.id}/report")
        missing = client.get(f"/api/v1/interviews/{finished.id}")
        history = client.get("/api/v1/interviews/history").json()

    assert deleted.status_code == 204
    assert deleted.content == b""
    assert missing.status_code == 404
    assert all(item["id"] != finished.id for item in history["items"])


def test_active_interview_cannot_be_deleted_as_a_report(tmp_path) -> None:
    app = create_app(_settings(tmp_path), use_config_file=False)
    active = InterviewSession(
        jd_text="Backend Engineer",
        resume_text="Python experience",
        mode=EndMode.BY_QUESTION_COUNT,
        question_limit=3,
    )

    with TestClient(app) as client:
        app.state.interview_repository.add(active)
        response = client.delete(f"/api/v1/interviews/{active.id}/report")
        still_present = app.state.interview_repository.get(active.id)

    assert response.status_code == 409
    assert still_present is not None

