"""Tests for the ``.model-config.json`` overlay.

The overlay is a file on disk that a user can hand-edit and that this process
writes, so the interesting cases are all about it being wrong: truncated,
containing junk keys, or holding values that would not produce a working
configuration.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.core.config import Settings
from app.core.model_config import (
    OVERLAY_FIELDS,
    clear_overrides,
    config_file_path,
    load_effective_settings,
    read_overrides,
    write_overrides,
)


def _settings(tmp_path: Path, **overrides) -> Settings:
    return Settings(
        _env_file=None,
        llm_provider="deepseek",
        llm_api_key="sk-env-key-1234",
        llm_model="deepseek-flash",
        model_config_path=str(tmp_path / "cfg.json"),
        **overrides,
    )


def test_no_file_means_no_overrides(tmp_path: Path) -> None:
    assert read_overrides(tmp_path / "absent.json") == {}


def test_round_trips_overlay_fields(tmp_path: Path) -> None:
    path = tmp_path / "cfg.json"
    write_overrides({"llm_provider": "anthropic", "llm_model": "claude-opus-5"}, path)
    assert read_overrides(path) == {
        "llm_provider": "anthropic",
        "llm_model": "claude-opus-5",
    }


def test_unknown_keys_are_dropped(tmp_path: Path) -> None:
    """A hand-edited file must not be able to reach past the allowlist."""
    path = tmp_path / "cfg.json"
    path.write_text(
        json.dumps({"llm_provider": "echo", "cors_origin_regex": ".*", "debug": True}),
        encoding="utf-8",
    )
    loaded = read_overrides(path)
    assert loaded == {"llm_provider": "echo"}
    assert "cors_origin_regex" not in loaded
    assert set(loaded) <= set(OVERLAY_FIELDS)


@pytest.mark.parametrize(
    "content",
    [
        "{ not json at all",
        '{"llm_provider": "deepseek"',  # truncated mid-write
        "[1, 2, 3]",  # valid JSON, wrong shape
        "",
    ],
)
def test_unusable_file_degrades_instead_of_failing(tmp_path: Path, content: str) -> None:
    """A bad config file must never be why the app will not start."""
    path = tmp_path / "cfg.json"
    path.write_text(content, encoding="utf-8")
    assert read_overrides(path) == {}


def test_write_is_atomic(tmp_path: Path) -> None:
    """No half-written file is ever visible, so a crash cannot corrupt it."""
    path = tmp_path / "cfg.json"
    write_overrides({"llm_provider": "echo"}, path)
    assert path.exists()
    assert not path.with_suffix(path.suffix + ".tmp").exists()


def test_clear_reports_whether_it_removed_anything(tmp_path: Path) -> None:
    path = tmp_path / "cfg.json"
    assert clear_overrides(path) is False
    write_overrides({"llm_provider": "echo"}, path)
    assert clear_overrides(path) is True
    assert not path.exists()


def test_overlay_takes_precedence_over_env(tmp_path: Path, monkeypatch) -> None:
    """Precedence: field defaults -> .env -> overlay."""
    monkeypatch.setenv("LLM_PROVIDER", "deepseek")
    monkeypatch.setenv("LLM_API_KEY", "sk-from-env-9999")
    monkeypatch.setenv("MODEL_CONFIG_PATH", str(tmp_path / "cfg.json"))

    write_overrides(
        {"llm_provider": "anthropic", "llm_model": "claude-opus-5", "llm_api_key": "sk-overlay-1111"},
        tmp_path / "cfg.json",
    )

    effective = load_effective_settings()
    assert effective.llm_provider == "anthropic"
    assert effective.llm_api_key == "sk-overlay-1111"


def test_env_still_used_for_fields_the_overlay_omits(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "deepseek")
    monkeypatch.setenv("LLM_API_KEY", "sk-from-env-9999")
    monkeypatch.setenv("MODEL_CONFIG_PATH", str(tmp_path / "cfg.json"))

    # Only the model is overridden; the key keeps coming from the environment.
    write_overrides({"llm_model": "deepseek-v4-pro"}, tmp_path / "cfg.json")

    effective = load_effective_settings()
    assert effective.llm_model == "deepseek-v4-pro"
    assert effective.llm_api_key == "sk-from-env-9999"


def test_config_path_follows_the_settings_override(tmp_path: Path) -> None:
    """Otherwise a test writing a config escapes into the repository root."""
    settings = _settings(tmp_path)
    assert config_file_path(settings) == tmp_path / "cfg.json"
    assert config_file_path(settings).parent == tmp_path


def test_default_path_sits_beside_the_backend_package() -> None:
    resolved = config_file_path()
    assert resolved.name == ".model-config.json"
    assert resolved.parent.name == "backend"
