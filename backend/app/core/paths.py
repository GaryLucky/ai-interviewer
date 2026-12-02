"""Runtime path helpers that work both in source checkouts and frozen builds.

When packaged inside the Electron desktop app, the backend executable lives in
a read-only application bundle (e.g. ``Program Files`` or ``MIRROR.app``).
Electron passes ``AI_INTERVIEWER_DATA_DIR`` pointing to a writable user-data
directory so SQLite databases, in-app config overlays, and downloaded voice
models persist outside the bundle. In local development and tests the variable
is unset and everything resolves to ``backend/`` as before.
"""

from __future__ import annotations

import os
from pathlib import Path

__all__ = ["backend_data_dir"]

#: ``backend/`` in a source checkout (two levels up from ``app/core/``).
_SOURCE_BACKEND_DIR = Path(__file__).resolve().parents[2]


def backend_data_dir() -> Path:
    override = os.environ.get("AI_INTERVIEWER_DATA_DIR", "").strip()
    if override:
        return Path(override).expanduser().resolve()
    return _SOURCE_BACKEND_DIR
