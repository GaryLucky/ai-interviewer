"""PostgreSQL adapter tests.

These need a real database, so they are skipped unless ``TEST_DATABASE_URL``
is set. The rest of the suite still runs offline; this is the only place that
proves the durable path works end to end.

    docker compose -f infra/compose.yaml up -d
    TEST_DATABASE_URL=postgresql://... python -m pytest tests/modules/interviews
"""

from __future__ import annotations

import os
from collections.abc import Iterator

import pytest

psycopg = pytest.importorskip("psycopg")
pytest.importorskip("psycopg_pool")

from app.modules.interviews.application.interview_service import InterviewService  # noqa: E402
from app.modules.interviews.domain.entities.interview import EndMode  # noqa: E402
from app.modules.interviews.infrastructure.repositories.postgres import (  # noqa: E402
    PostgresInterviewRepository,
)
from tests.conftest import JD_TEXT, RESUME_TEXT  # noqa: E402

DATABASE_URL = os.getenv("TEST_DATABASE_URL", "")


pytestmark = pytest.mark.skipif(
    not DATABASE_URL,
    reason="set TEST_DATABASE_URL to run PostgreSQL integration tests",
)


@pytest.fixture
def repository() -> Iterator[PostgresInterviewRepository]:
    repo = PostgresInterviewRepository(database_url=DATABASE_URL, ttl_seconds=60)
    try:
        yield repo
    finally:
        repo.close()


async def _session(service: InterviewService):
    return await service.create_session(
        jd_text=JD_TEXT,
        resume_text=RESUME_TEXT,
        mode=EndMode.BY_QUESTION_COUNT,
        question_limit=3,
    )


async def test_round_trip_preserves_the_whole_aggregate(
    service: InterviewService, repository: PostgresInterviewRepository
) -> None:
    session = await _session(service)
    try:
        repository.add(session)
        loaded = repository.get(session.id)

        assert loaded == session
        assert loaded is not None
        # Questions are part of the document, not a side table: a restart must
        # not lose the pending question the user is answering.
        assert loaded.current_question == session.current_question
    finally:
        repository.delete(session.id)


async def test_save_persists_mutations(
    service: InterviewService, repository: PostgresInterviewRepository
) -> None:
    session = await _session(service)
    try:
        repository.add(session)
        loaded = repository.get(session.id)
        assert loaded is not None
        loaded.resume_text = "改过的简历"
        repository.save(loaded)

        assert repository.get(session.id).resume_text == "改过的简历"
    finally:
        repository.delete(session.id)


async def test_expired_sessions_are_invisible(
    service: InterviewService,
) -> None:
    session = await _session(service)
    expired = PostgresInterviewRepository(database_url=DATABASE_URL, ttl_seconds=-1)
    try:
        expired.add(session)
        assert expired.get(session.id) is None
        assert expired.sweep() >= 1
    finally:
        expired.delete(session.id)
        expired.close()


async def test_delete_reports_whether_a_row_existed(
    service: InterviewService, repository: PostgresInterviewRepository
) -> None:
    session = await _session(service)
    repository.add(session)

    assert repository.delete(session.id) is True
    assert repository.delete(session.id) is False


async def test_session_survives_repository_restart(service: InterviewService) -> None:
    session = await _session(service)
    first = PostgresInterviewRepository(database_url=DATABASE_URL, ttl_seconds=60)
    first.add(session)
    first.close()

    second = PostgresInterviewRepository(database_url=DATABASE_URL, ttl_seconds=60)
    try:
        assert second.get(session.id) == session
    finally:
        second.delete(session.id)
        second.close()


def test_schema_migration_is_recorded(
    repository: PostgresInterviewRepository,
) -> None:
    # Constructing the repository applies migrations before accepting traffic.
    with psycopg.connect(DATABASE_URL) as connection:
        row = connection.execute(
            "SELECT checksum FROM interview_schema_migrations WHERE version = %s",
            ("0001",),
        ).fetchone()

    assert row is not None
    assert len(row[0]) == 64


async def test_history_query_is_newest_first(
    service: InterviewService, repository: PostgresInterviewRepository
) -> None:
    older = await _session(service)
    newer = await _session(service)
    repository.add(older)
    repository.add(newer)
    try:
        ids = [item.id for item in repository.list_recent(limit=100)]
        assert ids.index(newer.id) < ids.index(older.id)
    finally:
        repository.delete(older.id)
        repository.delete(newer.id)
