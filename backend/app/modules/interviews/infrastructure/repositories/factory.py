"""Standalone interview adapter factory; application composition lives in bootstrap."""

from app.core.config import Settings
from app.infrastructure.persistence.factory import create_database
from app.modules.interviews.domain.repositories.interview import InterviewRepository
from app.modules.interviews.infrastructure.repositories.sqlite import SQLiteInterviewRepository


def create_interview_repository(settings: Settings) -> InterviewRepository:
    database, reason = create_database(settings)
    kwargs = dict(
        storage=database, owns_storage=True,
        ttl_seconds=settings.session_ttl_minutes * 60,
        history_ttl_seconds=settings.history_retention_days * 24 * 60 * 60,
    )
    try:
        if database.storage_name == "postgres":
            from app.modules.interviews.infrastructure.repositories.postgres import PostgresInterviewRepository

            return PostgresInterviewRepository(**kwargs)
        return SQLiteInterviewRepository(**kwargs, fallback_reason=reason)
    except Exception:
        database.close()
        raise
