"""Standalone entry point for the packaged FastAPI backend.

Used by PyInstaller to produce ``ai-interviewer-backend`` (macOS/Linux) or
``ai-interviewer-backend.exe`` (Windows) bundled inside the Electron desktop
application.
"""

from __future__ import annotations

import multiprocessing
import os
import sys
from pathlib import Path


def _configure_bundled_nltk_data() -> None:
    if not getattr(sys, "frozen", False):
        return
    bundle_root = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    bundled_nltk = bundle_root / "nltk_data"
    if not bundled_nltk.is_dir():
        return

    existing = os.environ.get("NLTK_DATA", "")
    parts = [str(bundled_nltk)] + ([existing] if existing else [])
    os.environ["NLTK_DATA"] = os.pathsep.join(parts)

    try:
        import nltk  # type: ignore[import-untyped]

        if str(bundled_nltk) not in nltk.data.path:
            nltk.data.path.insert(0, str(bundled_nltk))
    except Exception:
        pass


def main() -> None:
    multiprocessing.freeze_support()
    print("[ai-interviewer-backend] Booting...", flush=True)
    _configure_bundled_nltk_data()

    import uvicorn
    from app.main import app

    host = os.environ.get("AI_INTERVIEWER_HOST", "127.0.0.1")
    port = int(os.environ.get("AI_INTERVIEWER_PORT", "8000"))
    print(f"[ai-interviewer-backend] Listening on http://{host}:{port}", flush=True)

    # One worker is intentional: providers and in-app configuration live in
    # process memory, and local model downloads must not race across workers.
    uvicorn.run(
        app,
        host=host,
        port=port,
        workers=1,
        log_level="info",
    )


if __name__ == "__main__":
    main()
