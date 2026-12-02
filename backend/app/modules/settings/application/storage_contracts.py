from __future__ import annotations

from pydantic import BaseModel

from app.core.config import SessionStorage


class StorageConfigUpdate(BaseModel):
    provider: SessionStorage
    sqlite_database_path: str = "data/ai-interviewer.sqlite3"
    # Empty means keep the currently configured URL. It is write-only.
    database_url: str | None = None


class StorageConfigResponse(BaseModel):
    configured_storage: SessionStorage
    active_storage: SessionStorage
    sqlite_database_path: str
    sqlite_resolved_path: str
    database_url_set: bool
    database_host_hint: str
    database_url_source: str = "none"
    fallback_reason: str = ""
    overridden_by_file: bool = False
    config_path: str = ""
