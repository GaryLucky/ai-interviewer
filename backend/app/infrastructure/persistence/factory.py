"""Choose the database once, so sibling repositories cannot diverge."""

import logging
from pathlib import Path

from app.core.config import Settings
from app.core.paths import backend_data_dir
from app.core.storage_config import resolve_postgres_connection
from app.infrastructure.persistence.sqlite import SQLiteStorage

logger = logging.getLogger(__name__)


def sqlite_path(settings: Settings) -> Path:
    path = Path(settings.sqlite_database_path).expanduser()
    return path if path.is_absolute() else backend_data_dir() / path


def create_database(settings: Settings):
    reason = ""
    if settings.session_storage == "postgres":
        try:
            connection = resolve_postgres_connection(settings)
            if not connection.url:
                raise RuntimeError("PostgreSQL 连接地址未配置。")
            from app.infrastructure.persistence.postgres import PostgresStorage

            return PostgresStorage(connection.url), reason
        except Exception as exc:
            reason = "PostgreSQL 不可用，已回退 SQLite。请检查服务状态和连接配置。"
            logger.warning("%s (%s)", reason, type(exc).__name__)
    return SQLiteStorage(sqlite_path(settings)), reason
