"""Storage selection is config-driven and defaults to SQLite."""

from __future__ import annotations

from app.core.config import Settings
from app.modules.interviews.infrastructure.repositories.factory import (
    create_interview_repository,
)
from app.modules.interviews.infrastructure.repositories.sqlite import (
    SQLiteInterviewRepository,
)


def _settings(**overrides) -> Settings:
    return Settings(
        _env_file=None,
        llm_provider="echo",
        stt_provider="disabled",
        **overrides,
    )


def test_sqlite_is_the_default_and_needs_no_database(tmp_path) -> None:
    repository = create_interview_repository(
        _settings(sqlite_database_path=str(tmp_path / "default.sqlite3"))
    )

    assert isinstance(repository, SQLiteInterviewRepository)
    assert repository.database_path.exists()
    repository.close()  # satisfies the same contract as the PostgreSQL adapter


def test_postgres_without_a_url_falls_back_to_sqlite(tmp_path) -> None:
    repository = create_interview_repository(
        _settings(
            session_storage="postgres",
            postgres_env_path=str(tmp_path / "missing.env"),
            sqlite_database_path=str(tmp_path / "fallback.sqlite3"),
        )
    )

    assert isinstance(repository, SQLiteInterviewRepository)
    assert "已回退 SQLite" in repository.fallback_reason
    repository.close()


def test_postgres_with_a_url_is_accepted() -> None:
    # Construction is not attempted here, so no database is required; the
    # factory's PostgreSQL path is covered by the TEST_DATABASE_URL test.
    settings = _settings(
        session_storage="postgres",
        database_url="postgresql://user:pass@127.0.0.1:5432/ai_interviewer",
    )

    assert settings.session_storage == "postgres"
    assert settings.database_url.startswith("postgresql://")

