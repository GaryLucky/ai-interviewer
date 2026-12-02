"""In-app model configuration that overlays ``.env``.

Why a separate file rather than rewriting ``.env``: ``.env`` is a hand-written
file full of explanatory comments and deliberate field ordering, and a form
that round-trips it would silently flatten all of that. Keeping the two apart
also gives a clean "reset to defaults" — delete the JSON and you are back to
exactly what ``.env`` says.

Why not a pydantic-settings source: adding one here would mean
``Settings(_env_file=None, ...)`` in the test suite still picks up whatever is
in the developer's config file, so tests would pass or fail depending on the
machine. The overlay is applied explicitly instead, and ``Settings`` stays a
pure function of its arguments.

Precedence, lowest to highest: field defaults → ``.env`` → this file.

Only a fixed allowlist of keys is honoured. The file is local and gitignored,
but it is still a file on disk that a user can edit by hand, and an unexpected
key silently overriding something like ``cors_origins`` would be a confusing
thing to debug.
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any

from app.core.config import Settings

__all__ = [
    "CONFIG_FILENAME",
    "OVERLAY_FIELDS",
    "config_file_path",
    "clear_overrides",
    "load_effective_settings",
    "read_overrides",
    "write_overrides",
]

logger = logging.getLogger(__name__)

CONFIG_FILENAME = ".model-config.json"

#: The only fields the in-app form may set. Deliberately narrow: this is "which
#: model do we talk to and how", not a general settings back door.
OVERLAY_FIELDS: tuple[str, ...] = (
    "llm_provider",
    "llm_model",
    "llm_api_key",
    "llm_base_url",
    "llm_supports_images",
    "llm_request_timeout_seconds",
    "llm_max_attempts",
    "llm_default_effort",
)

#: ``backend/`` — two levels up from ``app/core/``.
_DEFAULT_DIR = Path(__file__).resolve().parents[2]


def config_file_path(settings: Settings | None = None) -> Path:
    """Resolve the config location, allowing an override for tests."""
    configured = settings.model_config_path if settings is not None else ""
    if configured:
        return Path(configured).expanduser()
    return _DEFAULT_DIR / CONFIG_FILENAME


def read_overrides(path: Path | None = None) -> dict[str, Any]:
    """Load the overlay, ignoring anything unusable.

    A malformed or partially-written file degrades to "no overrides" with a
    warning rather than preventing startup — a bad config file must never be
    the reason the app will not boot, especially when the file is written by
    this same process and a crash mid-write is possible.
    """
    path = path or config_file_path()
    if not path.exists():
        return {}

    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        logger.warning("Ignoring unreadable model config at %s: %s", path, exc)
        return {}

    if not isinstance(raw, dict):
        logger.warning("Ignoring model config at %s: expected a JSON object", path)
        return {}

    unknown = set(raw) - set(OVERLAY_FIELDS)
    if unknown:
        logger.warning("Ignoring unsupported model config keys: %s", ", ".join(sorted(unknown)))
    return {key: value for key, value in raw.items() if key in OVERLAY_FIELDS}


def write_overrides(values: dict[str, Any], path: Path | None = None) -> Path:
    """Persist the overlay atomically.

    Written to a temporary file and renamed, so an interrupted save cannot
    leave a half-written config that the next startup would have to reject.
    """
    path = path or config_file_path()
    path.parent.mkdir(parents=True, exist_ok=True)

    payload = {key: value for key, value in values.items() if key in OVERLAY_FIELDS}
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)
    return path


def clear_overrides(path: Path | None = None) -> bool:
    """Delete the overlay. Returns whether a file was actually removed."""
    path = path or config_file_path()
    try:
        path.unlink()
        return True
    except FileNotFoundError:
        return False


def load_effective_settings(base: Settings | None = None) -> Settings:
    """Build the settings the app should actually run with.

    ``base`` — normally ``Settings()``, which reads ``.env`` and the
    environment — has the overlay applied on top. Pass an existing instance to
    preserve its non-overlay configuration; notably ``model_config_path``,
    which would otherwise silently revert to the default location and make a
    reset read the wrong file.

    Construction validates, so an overlay that would produce an unusable
    configuration raises here — at startup that is a hard failure, but
    ``apply_model_config`` builds first and only swaps on success, so the API
    path never leaves a broken provider running.
    """
    base = base or Settings()
    overrides = read_overrides(config_file_path(base))
    if not overrides:
        return base

    logger.info("Applying model config overlay: %s", ", ".join(sorted(overrides)))
    return base.model_copy(update=overrides)
