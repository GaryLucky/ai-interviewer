"""Application service for durable session storage selection."""

from __future__ import annotations

from pathlib import Path

from app.core.config import Settings
from app.core.paths import backend_data_dir
from app.core.storage_config import (
    clear_storage_overrides,
    read_storage_overrides,
    resolve_postgres_connection,
    storage_config_file_path,
    write_storage_overrides,
)
from app.modules.interviews.domain.repositories.interview import InterviewRepository
from app.modules.settings.application.storage_contracts import (
    StorageConfigResponse,
    StorageConfigUpdate,
)


class StorageConfigService:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def build_candidate(self, update: StorageConfigUpdate) -> tuple[Settings, dict[str, str]]:
        values = dict(self._settings.model_dump())
        values["session_storage"] = update.provider
        values["sqlite_database_path"] = update.sqlite_database_path.strip() or "data/ai-interviewer.sqlite3"
        if update.database_url and update.database_url.strip():
            values["database_url"] = update.database_url.strip()
        candidate = Settings(**values)
        overlay = {
            "session_storage": candidate.session_storage,
            "sqlite_database_path": candidate.sqlite_database_path,
        }
        if update.database_url and update.database_url.strip():
            overlay["database_url"] = update.database_url.strip()
        else:
            existing = read_storage_overrides(storage_config_file_path(self._settings))
            if existing.get("database_url"):
                overlay["database_url"] = existing["database_url"]
        return candidate, overlay

    def persist(self, overlay: dict[str, str]) -> Path:
        return write_storage_overrides(
            overlay,
            storage_config_file_path(self._settings),
        )

    def clear(self) -> bool:
        return clear_storage_overrides(storage_config_file_path(self._settings))

    def describe(self, repository: InterviewRepository) -> StorageConfigResponse:
        path = Path(self._settings.sqlite_database_path).expanduser()
        if not path.is_absolute():
            path = backend_data_dir() / path
        connection = resolve_postgres_connection(self._settings)
        overlay = read_storage_overrides(storage_config_file_path(self._settings))
        return StorageConfigResponse(
            configured_storage=self._settings.session_storage,
            active_storage=repository.storage_name,
            sqlite_database_path=self._settings.sqlite_database_path,
            sqlite_resolved_path=str(path.resolve()),
            database_url_set=bool(connection.url),
            database_host_hint=connection.host_hint,
            database_url_source=connection.source,
            fallback_reason=repository.fallback_reason,
            overridden_by_file=bool(overlay),
            config_path=str(storage_config_file_path(self._settings)),
        )
