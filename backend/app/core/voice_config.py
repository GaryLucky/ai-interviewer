"""Persistent in-app voice configuration overlay."""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any

from app.core.config import Settings

__all__ = [
    "VOICE_OVERLAY_FIELDS",
    "clear_voice_overrides",
    "load_effective_voice_settings",
    "read_voice_overrides",
    "voice_config_file_path",
    "write_voice_overrides",
]

logger = logging.getLogger(__name__)

VOICE_CONFIG_FILENAME = ".voice-config.json"
VOICE_OVERLAY_FIELDS: tuple[str, ...] = (
    "tts_provider",
    "tts_model_path",
    "tts_speed",
)

_DEFAULT_DIR = Path(__file__).resolve().parents[2]


def voice_config_file_path(settings: Settings | None = None) -> Path:
    configured = settings.voice_config_path if settings is not None else ""
    return Path(configured).expanduser() if configured else _DEFAULT_DIR / VOICE_CONFIG_FILENAME


def read_voice_overrides(path: Path | None = None) -> dict[str, Any]:
    path = path or voice_config_file_path()
    if not path.exists():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        logger.warning("Ignoring unreadable voice config at %s: %s", path, exc)
        return {}
    if not isinstance(raw, dict):
        logger.warning("Ignoring voice config at %s: expected a JSON object", path)
        return {}
    return {key: value for key, value in raw.items() if key in VOICE_OVERLAY_FIELDS}


def write_voice_overrides(values: dict[str, Any], path: Path | None = None) -> Path:
    path = path or voice_config_file_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {key: value for key, value in values.items() if key in VOICE_OVERLAY_FIELDS}
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    os.replace(temporary, path)
    return path


def clear_voice_overrides(path: Path | None = None) -> bool:
    path = path or voice_config_file_path()
    try:
        path.unlink()
        return True
    except FileNotFoundError:
        return False


def load_effective_voice_settings(settings: Settings) -> Settings:
    overrides = read_voice_overrides(voice_config_file_path(settings))
    return Settings(**(settings.model_dump() | overrides)) if overrides else settings
