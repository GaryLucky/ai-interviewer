"""Persisted storage selection layered over environment settings."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlsplit

from app.core.config import Settings

CONFIG_FILENAME = ".storage-config.json"
OVERLAY_FIELDS = ("session_storage", "database_url", "sqlite_database_path")
_DEFAULT_DIR = Path(__file__).resolve().parents[2]
_REPOSITORY_DIR = Path(__file__).resolve().parents[3]


@dataclass(frozen=True, slots=True)
class ResolvedPostgresConnection:
    url: str = ""
    source: str = "none"
    host_hint: str = ""


def _host_hint(url: str) -> str:
    try:
        parsed = urlsplit(url)
        host = parsed.hostname or "configured"
        return f"{host}:{parsed.port}" if parsed.port else host
    except ValueError:
        return "configured"


def _read_env_values(path: Path) -> dict[str, str]:
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return {}
    values: dict[str, str] = {}
    for raw_line in lines:
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
            value = value[1:-1]
        values[key] = value
    return values


def resolve_postgres_connection(settings: Settings) -> ResolvedPostgresConnection:
    """Resolve an explicit URL or the repository's local Docker settings.

    Credentials from ``infra/.env`` remain in memory and are never copied to
    the UI settings file or returned by the settings API.
    """

    if settings.database_url:
        return ResolvedPostgresConnection(
            url=settings.database_url,
            source="configured",
            host_hint=_host_hint(settings.database_url),
        )

    env_path = (
        Path(settings.postgres_env_path).expanduser()
        if settings.postgres_env_path
        else _REPOSITORY_DIR / "infra" / ".env"
    )
    values = _read_env_values(env_path)
    user = values.get("POSTGRES_USER", "")
    password = values.get("POSTGRES_PASSWORD", "")
    database = values.get("POSTGRES_DB", "")
    if not (user and password and database):
        return ResolvedPostgresConnection()

    url = (
        f"postgresql://{quote(user, safe='')}:{quote(password, safe='')}"
        f"@127.0.0.1:5432/{quote(database, safe='')}"
    )
    return ResolvedPostgresConnection(
        url=url,
        source="infra_env",
        host_hint="127.0.0.1:5432",
    )


def storage_config_file_path(settings: Settings | None = None) -> Path:
    configured = settings.storage_config_path if settings is not None else ""
    return Path(configured).expanduser() if configured else _DEFAULT_DIR / CONFIG_FILENAME


def read_storage_overrides(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(raw, dict):
        return {}
    return {key: value for key, value in raw.items() if key in OVERLAY_FIELDS}


def write_storage_overrides(values: dict[str, Any], path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {key: value for key, value in values.items() if key in OVERLAY_FIELDS}
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temporary, path)
    return path


def clear_storage_overrides(path: Path) -> bool:
    try:
        path.unlink()
        return True
    except FileNotFoundError:
        return False


def load_effective_storage_settings(base: Settings) -> Settings:
    overrides = read_storage_overrides(storage_config_file_path(base))
    return base.model_copy(update=overrides) if overrides else base
