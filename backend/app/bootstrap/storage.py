"""Compose sibling repositories and own their shared database lifetime."""

from dataclasses import dataclass, field
from threading import Lock
from typing import Any

from app.core.config import Settings
from app.infrastructure.persistence.factory import create_database
from app.modules.interviews.domain.repositories.interview import InterviewRepository
from app.modules.interviews.infrastructure.repositories.sqlite import SQLiteInterviewRepository
from app.modules.materials.domain.library import MaterialLibrary
from app.modules.materials.infrastructure.library import SQLiteMaterialLibrary


@dataclass
class StorageRuntime:
    database: Any
    interviews: InterviewRepository
    materials: MaterialLibrary
    question_banks: Any = None
    _requests: int = 0
    _retired: bool = False
    _closed: bool = False
    _lock: Any = field(default_factory=Lock)

    def acquire(self) -> None:
        with self._lock:
            if self._retired or self._closed:
                raise RuntimeError("Storage runtime is retired")
            self._requests += 1

    def _close_if_idle(self) -> None:
        close = False
        with self._lock:
            if self._retired and not self._requests and not self._closed:
                self._closed = True
                close = True
        if close:
            self.database.close()

    def release(self) -> None:
        with self._lock:
            if self._requests <= 0:
                raise RuntimeError("Unbalanced storage lease")
            self._requests -= 1
        self._close_if_idle()

    def retire(self) -> None:
        with self._lock:
            self._retired = True
        self._close_if_idle()


def create_storage_runtime(settings: Settings) -> StorageRuntime:
    database, reason = create_database(settings)
    kwargs = dict(
        storage=database, ttl_seconds=settings.session_ttl_minutes * 60,
        history_ttl_seconds=settings.history_retention_days * 24 * 60 * 60,
    )
    try:
        if database.storage_name == "postgres":
            from app.modules.interviews.infrastructure.repositories.postgres import PostgresInterviewRepository
            from app.modules.materials.infrastructure.library import PostgresMaterialLibrary

            interviews = PostgresInterviewRepository(**kwargs)
            materials = PostgresMaterialLibrary(database)
        else:
            interviews = SQLiteInterviewRepository(**kwargs, fallback_reason=reason)
            materials = SQLiteMaterialLibrary(database)
        from app.modules.materials.infrastructure.question_banks import SQLQuestionBankRepository
        return StorageRuntime(database, interviews, materials, question_banks=SQLQuestionBankRepository(database, materials))
    except Exception:
        database.close()
        raise
