from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def _app(tmp_path: Path):
    settings = Settings(
        _env_file=None,
        llm_provider="echo",
        stt_provider="disabled",
        tts_provider="browser",
        session_storage="sqlite",
        sqlite_database_path=str(tmp_path / "default.sqlite3"),
        storage_config_path=str(tmp_path / "storage-config.json"),
        postgres_env_path=str(tmp_path / "missing.env"),
    )
    return create_app(settings, use_config_file=False)


def test_storage_defaults_to_durable_sqlite(tmp_path: Path) -> None:
    app = _app(tmp_path)
    with TestClient(app) as client:
        response = client.get("/api/v1/settings/storage")
        health = client.get("/health").json()

    assert response.status_code == 200
    assert response.json()["configured_storage"] == "sqlite"
    assert response.json()["active_storage"] == "sqlite"
    assert health["session_storage"] == "sqlite"


def test_unconfigured_postgres_is_saved_but_falls_back_to_sqlite(tmp_path: Path) -> None:
    app = _app(tmp_path)
    with TestClient(app) as client:
        response = client.put(
            "/api/v1/settings/storage",
            json={
                "provider": "postgres",
                "sqlite_database_path": str(tmp_path / "fallback.sqlite3"),
            },
        )
        health = client.get("/health").json()

    body = response.json()
    assert response.status_code == 200
    assert body["configured_storage"] == "postgres"
    assert body["active_storage"] == "sqlite"
    assert "已回退 SQLite" in body["fallback_reason"]
    assert health["configured_session_storage"] == "postgres"
    assert health["session_storage"] == "sqlite"


def test_database_url_is_write_only_and_reset_restores_environment(tmp_path: Path) -> None:
    app = _app(tmp_path)
    secret = "postgresql://user:very-secret@127.0.0.1:1/interviews"
    with TestClient(app) as client:
        saved = client.put(
            "/api/v1/settings/storage",
            json={
                "provider": "sqlite",
                "sqlite_database_path": str(tmp_path / "chosen.sqlite3"),
                "database_url": secret,
            },
        )
        reset = client.delete("/api/v1/settings/storage")

    assert secret not in json.dumps(saved.json())
    assert saved.json()["database_url_set"] is True
    assert saved.json()["active_storage"] == "sqlite"
    assert reset.json()["configured_storage"] == "sqlite"
    assert reset.json()["overridden_by_file"] is False
