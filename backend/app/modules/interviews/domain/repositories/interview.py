"""Domain persistence contract for interview sessions."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from app.modules.interviews.domain.entities.interview import InterviewSession

__all__ = ["InterviewRepository"]


@runtime_checkable
class InterviewRepository(Protocol):
    storage_name: str
    fallback_reason: str

    def add(self, session: InterviewSession) -> None:
        """Store a new session."""
        ...

    def get(self, session_id: str) -> InterviewSession | None:
        """Return a detached copy, or None if absent or expired."""
        ...

    def save(self, session: InterviewSession) -> None:
        """Persist changes to an existing session."""
        ...

    def list_recent(self, *, limit: int, offset: int = 0) -> list[InterviewSession]:
        """Newest non-expired sessions, detached from storage."""
        ...

    def delete(self, session_id: str) -> bool: ...

    def close(self) -> None:
        """Release held resources. Safe to call more than once."""
        ...
