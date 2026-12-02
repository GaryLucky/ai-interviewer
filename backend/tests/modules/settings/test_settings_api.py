"""Tests for the model-configuration API.

The two properties worth protecting, both of which were violated by an earlier
draft and caught by testing:

* a rejected save must leave the running provider untouched, and
* the API key must never appear in a response body.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app

ENV_KEY = "sk-env-key-4b67"


@pytest.fixture
def config_path(tmp_path: Path) -> Path:
    return tmp_path / "model-config.json"


@pytest.fixture
def client(config_path: Path) -> TestClient:
    settings = Settings(
        _env_file=None,
        llm_provider="deepseek",
        llm_model="deepseek-flash",
        llm_api_key=ENV_KEY,
        model_config_path=str(config_path),
        sqlite_database_path=str(config_path.parent / "sessions.sqlite3"),
    )
    # use_config_file=False: the app under test must not read a developer's
    # real saved config, only the one this fixture writes.
    with TestClient(create_app(settings, use_config_file=False)) as test_client:
        yield test_client


def _read(client: TestClient) -> dict:
    response = client.get("/api/v1/settings/model")
    assert response.status_code == 200
    return response.json()


def _save(client: TestClient, **payload) -> object:
    return client.put("/api/v1/settings/model", json=payload)


# ----------------------------------------------------------------------
# Reading
# ----------------------------------------------------------------------


def test_reports_the_effective_configuration(client: TestClient) -> None:
    body = _read(client)
    assert body["provider"] == "deepseek"
    assert body["model"] == "deepseek-flash"
    assert body["api_key_set"] is True
    assert body["supports_images"] is True  # deepseek-flash accepts images
    assert body["overridden_by_file"] is False


def test_the_api_key_is_never_returned(client: TestClient) -> None:
    """Only a recognisable suffix, so the user can tell which key is loaded."""
    body = _read(client)
    assert body["api_key_hint"] == "…4b67"
    assert ENV_KEY not in json.dumps(body)
    assert ENV_KEY not in json.dumps(client.get("/health").json())


def test_offers_provider_presets(client: TestClient) -> None:
    ids = [preset["id"] for preset in _read(client)["presets"]]
    assert ids == ["deepseek", "openai", "anthropic", "openai_compatible", "echo"]


# ----------------------------------------------------------------------
# Saving
# ----------------------------------------------------------------------


def test_switching_provider_requires_a_key(client: TestClient, config_path: Path) -> None:
    """Otherwise the previous provider's key is carried across silently.

    The saved config would look fine and then fail on every question, which
    reads as "the app broke" rather than "the key is wrong".
    """
    before = client.get("/health").json()["llm_provider"]

    response = _save(
        client, provider="anthropic", model="claude-opus-5", base_url="", api_key=""
    )

    assert response.status_code == 400
    assert "API Key" in response.json()["error"]["message"]
    # Nothing applied, nothing persisted.
    assert client.get("/health").json()["llm_provider"] == before
    assert not config_path.exists()


def test_a_successful_save_takes_effect_without_a_restart(
    client: TestClient, config_path: Path
) -> None:
    response = _save(
        client,
        provider="anthropic",
        model="claude-opus-5",
        base_url="",
        api_key="sk-ant-brand-new-9999",
    )

    assert response.status_code == 200
    # The swap is observable on the very next request.
    assert client.get("/health").json()["llm_provider"] == "anthropic"
    assert config_path.exists()
    # And the response describes the new state, not the one it replaced.
    assert response.json()["model"] == "claude-opus-5"
    assert response.json()["api_key_hint"] == "…9999"


def test_an_existing_key_survives_an_edit_that_omits_it(client: TestClient) -> None:
    """Leaving the key field blank means "keep", not "clear"."""
    _save(
        client,
        provider="anthropic",
        model="claude-opus-5",
        base_url="",
        api_key="sk-ant-keepme-7777",
    )
    body = _save(
        client, provider="anthropic", model="claude-sonnet-5", base_url="", api_key=""
    ).json()

    assert body["model"] == "claude-sonnet-5"
    assert body["api_key_hint"] == "…7777"


def test_a_key_from_env_is_not_copied_into_the_file(
    client: TestClient, config_path: Path
) -> None:
    """The overlay stores only what the user actually typed."""
    _save(client, provider="deepseek", model="deepseek-v4-pro", base_url="", api_key="")

    stored = json.loads(config_path.read_text(encoding="utf-8"))
    assert "llm_api_key" not in stored
    assert ENV_KEY not in config_path.read_text(encoding="utf-8")


def test_supplied_key_is_stored(client: TestClient, config_path: Path) -> None:
    _save(
        client,
        provider="deepseek",
        model="deepseek-flash",
        base_url="",
        api_key="sk-typed-by-user-2222",
    )
    stored = json.loads(config_path.read_text(encoding="utf-8"))
    assert stored["llm_api_key"] == "sk-typed-by-user-2222"


def test_an_invalid_configuration_is_rejected(client: TestClient, config_path: Path) -> None:
    response = _save(client, provider="not-a-provider", model="x", base_url="", api_key="k")

    assert response.status_code == 422  # rejected by the request schema
    assert not config_path.exists()


def test_switching_to_echo_needs_no_key(client: TestClient) -> None:
    """Offline mode is the one provider that legitimately has no credential."""
    response = _save(client, provider="echo", model="echo", base_url="", api_key="")
    assert response.status_code == 200
    assert client.get("/health").json()["llm_provider"] == "echo"


# ----------------------------------------------------------------------
# Image capability
# ----------------------------------------------------------------------


def test_supports_images_follows_the_selected_model(client: TestClient) -> None:
    """The bug this replaces: it was hardcoded True, so a text-only model
    still advertised image input and the JD paste failed only after the user
    had pasted something."""
    _save(
        client,
        provider="deepseek",
        model="deepseek-v4-pro",
        base_url="",
        api_key="sk-x-1234",
    )
    assert client.get("/health").json()["llm_supports_images"] is False

    _save(
        client,
        provider="deepseek",
        model="deepseek-flash",
        base_url="",
        api_key="",
    )
    assert client.get("/health").json()["llm_supports_images"] is True


def test_image_support_can_be_overridden_manually(client: TestClient) -> None:
    """For models the capability table has never heard of."""
    _save(
        client,
        provider="openai_compatible",
        model="some-self-hosted-vlm",
        base_url="http://127.0.0.1:9999/v1",
        api_key="sk-x-1234",
        supports_images=True,
    )
    body = _read(client)
    assert body["supports_images"] is True
    assert body["supports_images_overridden"] is True


# ----------------------------------------------------------------------
# Resetting
# ----------------------------------------------------------------------


def test_reset_returns_to_the_env_configuration(client: TestClient, config_path: Path) -> None:
    _save(
        client,
        provider="anthropic",
        model="claude-opus-5",
        base_url="",
        api_key="sk-ant-temp-5555",
    )
    assert config_path.exists()

    body = client.delete("/api/v1/settings/model").json()

    assert body["provider"] == "deepseek"
    assert body["model"] == "deepseek-flash"
    assert body["overridden_by_file"] is False
    assert not config_path.exists()
    assert client.get("/health").json()["llm_provider"] == "deepseek"


# ----------------------------------------------------------------------
# Connectivity probe
# ----------------------------------------------------------------------


def test_probe_reports_offline_mode_without_calling_out(client: TestClient) -> None:
    response = client.post(
        "/api/v1/settings/model/test",
        json={"provider": "echo", "model": "echo", "base_url": "", "api_key": ""},
    )
    assert response.status_code == 200
    assert response.json()["ok"] is True
    assert "离线" in response.json()["message"]


def test_probe_does_not_persist_anything(client: TestClient, config_path: Path) -> None:
    client.post(
        "/api/v1/settings/model/test",
        json={"provider": "echo", "model": "echo", "base_url": "", "api_key": ""},
    )
    assert not config_path.exists()
    assert client.get("/health").json()["llm_provider"] == "deepseek"


def test_probe_may_switch_provider_without_a_key(client: TestClient) -> None:
    """Testing before typing a key is a legitimate thing to want."""
    response = client.post(
        "/api/v1/settings/model/test",
        json={"provider": "echo", "model": "echo", "base_url": "", "api_key": ""},
    )
    assert response.status_code == 200
