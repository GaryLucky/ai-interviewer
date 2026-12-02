"""File-backed SQLite adapter used as the zero-configuration default."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.modules.interviews.domain.entities.interview import InterviewSession
from app.infrastructure.persistence.sqlite import SQLiteStorage

__all__ = ["SQLiteInterviewRepository"]

_SCHEMA = """
CREATE TABLE IF NOT EXISTS interview_sessions (
    id          TEXT PRIMARY KEY,
    payload     TEXT NOT NULL,
    expires_at  TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    ended_at    TEXT,
    status      TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS interview_sessions_expires_at_idx
    ON interview_sessions (expires_at);
CREATE INDEX IF NOT EXISTS interview_sessions_created_at_idx
    ON interview_sessions (created_at DESC);
CREATE INDEX IF NOT EXISTS interview_sessions_status_created_at_idx
    ON interview_sessions (status, created_at DESC);
"""


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class SQLiteInterviewRepository:
    storage_name = "sqlite"

    def __init__(
        self,
        *,
        database_path: str | Path | None = None,
        ttl_seconds: float,
        history_ttl_seconds: float | None = None,
        fallback_reason: str = "",
        storage: SQLiteStorage | None = None,
        owns_storage: bool | None = None,
    ) -> None:
        if storage is None and database_path is None:
            raise ValueError("database_path or storage is required")
        self._storage = storage if storage is not None else SQLiteStorage(database_path)
        self._owns_storage = owns_storage if owns_storage is not None else storage is None
        self.database_path = self._storage.database_path
        self.fallback_reason = fallback_reason
        self._ttl_seconds = ttl_seconds
        self._history_ttl_seconds = history_ttl_seconds or ttl_seconds
        self._lock = self._storage.lock
        self._connection = self._storage.connection
        with self._lock, self._connection:
            self._connection.executescript(_SCHEMA)

    def _expiry(self, session: InterviewSession) -> str:
        ttl = self._history_ttl_seconds if session.is_finished else self._ttl_seconds
        return (_utcnow() + timedelta(seconds=ttl)).isoformat()

    def _upsert(self, session: InterviewSession) -> None:
        payload = json.dumps(session.model_dump(mode="json"), ensure_ascii=False)
        now = _utcnow().isoformat()
        with self._lock, self._connection:
            self._connection.execute(
                """
                INSERT INTO interview_sessions
                    (id, payload, expires_at, created_at, ended_at, status, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    payload=excluded.payload,
                    expires_at=excluded.expires_at,
                    created_at=excluded.created_at,
                    ended_at=excluded.ended_at,
                    status=excluded.status,
                    updated_at=excluded.updated_at
                """,
                (
                    session.id,
                    payload,
                    self._expiry(session),
                    session.created_at.isoformat(),
                    session.ended_at.isoformat() if session.ended_at else None,
                    session.status.value,
                    now,
                ),
            )

    def add(self, session: InterviewSession) -> None:
        self._upsert(session)

    def get(self, session_id: str) -> InterviewSession | None:
        with self._lock:
            row = self._connection.execute(
                "SELECT payload FROM interview_sessions WHERE id = ? AND expires_at > ?",
                (session_id, _utcnow().isoformat()),
            ).fetchone()
        return InterviewSession.model_validate_json(row["payload"]) if row else None

    def save(self, session: InterviewSession) -> None:
        self._upsert(session)

    def list_recent(self, *, limit: int, offset: int = 0) -> list[InterviewSession]:
        with self._lock:
            rows = self._connection.execute(
                "SELECT payload FROM interview_sessions WHERE expires_at > ? "
                "ORDER BY created_at DESC LIMIT ? OFFSET ?",
                (_utcnow().isoformat(), limit, offset),
            ).fetchall()
        return [InterviewSession.model_validate_json(row["payload"]) for row in rows]

    def delete(self, session_id: str) -> bool:
        with self._lock, self._connection:
            cursor = self._connection.execute(
                "DELETE FROM interview_sessions WHERE id = ?", (session_id,)
            )
        return cursor.rowcount > 0

    def sweep(self) -> int:
        with self._lock, self._connection:
            cursor = self._connection.execute(
                "DELETE FROM interview_sessions WHERE expires_at <= ?",
                (_utcnow().isoformat(),),
            )
        return cursor.rowcount

    def close(self) -> None:
        if self._owns_storage:
            self._storage.close()
