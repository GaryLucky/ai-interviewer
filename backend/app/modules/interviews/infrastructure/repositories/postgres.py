"""PostgreSQL adapter for the interview repository contract.

One aggregate per row: the whole :class:`InterviewSession` is stored as JSONB.
Every service reads and writes a session as a unit, so a document column
matches the access pattern and stays correct when the aggregate gains fields —
no migration is needed for a new question attribute, only for a change to how
sessions are queried. ``expires_at`` is a real column (and indexed) so TTL
eviction is a single indexed predicate rather than a scan over JSON.

The application never needs PostgreSQL unless ``SESSION_STORAGE=postgres``;
the factory imports this module lazily so SQLite mode runs without psycopg.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from psycopg.types.json import Jsonb

from app.modules.interviews.domain.entities.interview import InterviewSession
from app.infrastructure.persistence.postgres import PostgresStorage

__all__ = ["PostgresInterviewRepository"]

_UPSERT = """
INSERT INTO interview_sessions (id, payload, expires_at, created_at, ended_at, status)
VALUES (%s, %s, %s, %s, %s, %s)
ON CONFLICT (id) DO UPDATE
    SET payload = EXCLUDED.payload,
        expires_at = EXCLUDED.expires_at,
        created_at = EXCLUDED.created_at,
        ended_at = EXCLUDED.ended_at,
        status = EXCLUDED.status,
        updated_at = now()
"""


class PostgresInterviewRepository:
    """Durable adapter. Sessions survive a backend restart until their TTL."""

    storage_name = "postgres"
    fallback_reason = ""

    def __init__(
        self,
        *,
        database_url: str | None = None,
        ttl_seconds: float,
        history_ttl_seconds: float | None = None,
        pool_size: int = 4,
        connect_timeout: float = 10.0,
        storage: PostgresStorage | None = None,
        owns_storage: bool | None = None,
    ) -> None:
        if storage is None and database_url is None:
            raise ValueError("database_url or storage is required")
        self._ttl_seconds = ttl_seconds
        self._history_ttl_seconds = history_ttl_seconds or ttl_seconds
        self._owns_storage = owns_storage if owns_storage is not None else storage is None
        self._storage = storage if storage is not None else PostgresStorage(
            database_url, pool_size=pool_size, connect_timeout=connect_timeout
        )
        self._pool = self._storage.pool

    def _expires_at(self, session: InterviewSession) -> datetime:
        ttl = self._history_ttl_seconds if session.is_finished else self._ttl_seconds
        return datetime.now(timezone.utc) + timedelta(seconds=ttl)

    def _upsert(self, session: InterviewSession) -> None:
        # `mode="json"` is what makes datetimes and StrEnum values portable
        # through JSONB; `get()` reconstructs them with `model_validate`.
        payload = Jsonb(session.model_dump(mode="json"))
        with self._pool.connection() as connection:
            connection.execute(
                _UPSERT,
                (
                    session.id,
                    payload,
                    self._expires_at(session),
                    session.created_at,
                    session.ended_at,
                    session.status.value,
                ),
            )

    def add(self, session: InterviewSession) -> None:
        self._upsert(session)

    def get(self, session_id: str) -> InterviewSession | None:
        with self._pool.connection() as connection:
            row = connection.execute(
                "SELECT payload FROM interview_sessions "
                "WHERE id = %s AND expires_at > now()",
                (session_id,),
            ).fetchone()
        return InterviewSession.model_validate(row[0]) if row else None

    def save(self, session: InterviewSession) -> None:
        self._upsert(session)

    def list_recent(self, *, limit: int, offset: int = 0) -> list[InterviewSession]:
        with self._pool.connection() as connection:
            rows = connection.execute(
                "SELECT payload FROM interview_sessions "
                "WHERE expires_at > now() "
                "ORDER BY created_at DESC LIMIT %s OFFSET %s",
                (limit, offset),
            ).fetchall()
        return [InterviewSession.model_validate(row[0]) for row in rows]

    def delete(self, session_id: str) -> bool:
        with self._pool.connection() as connection:
            cursor = connection.execute(
                "DELETE FROM interview_sessions WHERE id = %s",
                (session_id,),
            )
            return cursor.rowcount > 0

    def sweep(self) -> int:
        """Drop expired sessions. Safe to call at any time."""
        with self._pool.connection() as connection:
            cursor = connection.execute(
                "DELETE FROM interview_sessions WHERE expires_at <= now()"
            )
            return cursor.rowcount

    def close(self) -> None:
        """Close the pool and every idle connection. Idempotent."""
        if self._owns_storage:
            self._storage.close()
