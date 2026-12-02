"""Voice configuration saves independently and applies immediately."""

from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def _public_payload(body: dict, **overrides: object) -> dict:
    payload = {
        key: value
        for key, value in body.items()
        if key
        not in {"overridden_by_file", "config_path"}
    }
    payload.update(overrides)
    return payload


def test_voice_config_can_be_saved_and_reset(tmp_path: Path) -> None:
    config_path = tmp_path / "voice.json"
    settings = Settings(
        _env_file=None,
        llm_provider="echo",
        stt_provider="disabled",
        tts_provider="melo",
        voice_config_path=str(config_path),
        sqlite_database_path=str(tmp_path / "sessions.sqlite3"),
    )
    app = create_app(settings, use_config_file=False)

    with TestClient(app) as client:
        before = client.get("/api/v1/settings/voice").json()
        assert before["provider"] == "melo"

        payload = _public_payload(before, provider="browser", speed=1.35)
        saved = client.put("/api/v1/settings/voice", json=payload)
        assert saved.status_code == 200
        assert saved.json()["provider"] == "browser"
        assert saved.json()["speed"] == 1.35
        assert client.get("/health").json()["tts_provider"] == "browser"
        assert config_path.exists()

        reset = client.delete("/api/v1/settings/voice")
        assert reset.status_code == 200
        assert reset.json()["provider"] == "melo"
        assert not config_path.exists()


def test_browser_preview_returns_not_available_without_persisting(tmp_path: Path) -> None:
    config_path = tmp_path / "voice.json"
    settings = Settings(
        _env_file=None,
        llm_provider="echo",
        stt_provider="disabled",
        tts_provider="melo",
        voice_config_path=str(config_path),
        sqlite_database_path=str(tmp_path / "sessions.sqlite3"),
    )

    with TestClient(create_app(settings, use_config_file=False)) as client:
        current = client.get("/api/v1/settings/voice").json()
        response = client.post(
            "/api/v1/settings/voice/preview",
            json={
                "text": "试听文本",
                "config": _public_payload(current, provider="browser"),
            },
        )

        assert response.status_code == 501
        assert response.json()["error"]["code"] == "not_available"
        assert not config_path.exists()
        assert client.get("/health").json()["tts_provider"] == "melo"



