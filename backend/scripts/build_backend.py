"""Build a standalone FastAPI backend bundle with PyInstaller.

Produces ``backend/dist/ai-interviewer-backend/`` containing the native binary
and its runtime dependencies so Electron can embed it via ``extraResources``.
Works on both Windows and macOS using the active Python environment.
"""

from __future__ import annotations

import importlib.util
import os
import shutil
import subprocess
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
ENTRY_SCRIPT = BACKEND_DIR / "server_entry.py"
DIST_DIR = BACKEND_DIR / "dist"
BUILD_DIR = BACKEND_DIR / "build"
NLTK_STAGE_DIR = BUILD_DIR / "nltk_data"
APP_NAME = "ai-interviewer-backend"

# Required packages whose dynamic imports or data files PyInstaller misses.
COLLECT_ALL_PACKAGES = (
    "sherpa_onnx",
    "av",
    "tiktoken_ext",
)

COLLECT_DATA_PACKAGES = (
    "piper",
    "unstructured",
    "filetype",
    "pdfminer",
    "docx",
    "tiktoken",
    "certifi",
    "charset_normalizer",
)

COLLECT_SUBMODULES_PACKAGES = (
    "uvicorn",
    "langchain_deepseek",
    "langchain_openai",
    "langchain_core",
    "anthropic",
    "psycopg",
    "psycopg_pool",
    "pydantic_settings",
)

HIDDEN_IMPORTS = (
    "app.infrastructure.persistence.postgres",
    "app.modules.speech.infrastructure.local_sensevoice",
    "app.modules.speech.infrastructure.tts",
    "unstructured.partition.pdf",
    "unstructured.partition.docx",
    "unstructured.partition.md",
    "unstructured.partition.text",
    "piper",
    "piper.voice",
    "uvicorn.logging",
    "uvicorn.loops.auto",
    "uvicorn.protocols.http.auto",
    "uvicorn.protocols.websockets.auto",
    "uvicorn.lifespan.on",
    "multipart",
    "python_multipart",
)

# Exclude heavy optional packages that may exist in a shared developer Python
# environment (e.g. conda) but are never used at runtime by this backend.
EXCLUDE_MODULES = (
    "torch",
    "torchvision",
    "torchaudio",
    "pytorch_lightning",
    "lightning",
    "cv2",
    "scipy",
    "pandas",
    "matplotlib",
    "numba",
    "llvmlite",
    "sklearn",
    "sympy",
    "tensorflow",
    "keras",
    "piper.train",
    "google.cloud",
    "IPython",
    "jupyter",
    "notebook",
    "tkinter",
    "PyQt5",
    "PyQt6",
    "PySide6",
    "pytest",
)


def _has_module(name: str) -> bool:
    top_level = name.split(".", 1)[0]
    return importlib.util.find_spec(top_level) is not None


def _ensure_nltk_data() -> None:
    NLTK_STAGE_DIR.mkdir(parents=True, exist_ok=True)
    needed = (
        ("tokenizers/punkt_tab", "punkt_tab"),
        ("taggers/averaged_perceptron_tagger_eng", "averaged_perceptron_tagger_eng"),
    )
    missing: list[str] = []
    for rel_path, package_name in needed:
        target = NLTK_STAGE_DIR / rel_path
        if target.exists():
            continue
        # Reuse existing user-installed NLTK data if present so offline builds work.
        copied = False
        try:
            import nltk  # type: ignore[import-untyped]

            for base in nltk.data.path:
                candidate = Path(base) / rel_path
                if candidate.exists():
                    target.parent.mkdir(parents=True, exist_ok=True)
                    if candidate.is_dir():
                        shutil.copytree(candidate, target, dirs_exist_ok=True)
                    else:
                        shutil.copy2(candidate, target)
                    copied = True
                    break
        except Exception:
            pass
        if not copied:
            missing.append(package_name)

    if missing:
        print(f"[build_backend] Downloading NLTK data: {', '.join(missing)}")
        subprocess.run(
            [
                sys.executable,
                "-m",
                "nltk.downloader",
                "-d",
                str(NLTK_STAGE_DIR),
                *missing,
            ],
            check=True,
        )


def _add_data_arg(source: Path, destination: str) -> str:
    return f"{source}{os.pathsep}{destination}"


def main() -> None:
    if not _has_module("PyInstaller"):
        raise SystemExit(
            "PyInstaller is not installed in the active Python environment.\n"
            f"Run: {sys.executable} -m pip install -r {BACKEND_DIR / 'requirements-build.txt'}"
        )

    _ensure_nltk_data()

    migrations_dir = BACKEND_DIR / "app" / "infrastructure" / "persistence" / "migrations"
    cmd: list[str] = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onedir",
        "--console",
        "--name",
        APP_NAME,
        "--distpath",
        str(DIST_DIR),
        "--workpath",
        str(BUILD_DIR / "pyinstaller"),
        "--specpath",
        str(BUILD_DIR),
        "--paths",
        str(BACKEND_DIR),
        "--add-data",
        _add_data_arg(migrations_dir, "app/infrastructure/persistence/migrations"),
        "--add-data",
        _add_data_arg(NLTK_STAGE_DIR, "nltk_data"),
    ]

    for pkg in COLLECT_ALL_PACKAGES:
        if _has_module(pkg):
            cmd.extend(["--collect-all", pkg])

    for pkg in COLLECT_DATA_PACKAGES:
        if _has_module(pkg):
            cmd.extend(["--collect-data", pkg])

    if _has_module("piper"):
        cmd.extend(["--collect-binaries", "piper"])

    for pkg in COLLECT_SUBMODULES_PACKAGES:
        if _has_module(pkg):
            cmd.extend(["--collect-submodules", pkg])

    for mod in HIDDEN_IMPORTS:
        if _has_module(mod):
            cmd.extend(["--hidden-import", mod])

    for mod in EXCLUDE_MODULES:
        cmd.extend(["--exclude-module", mod])

    cmd.append(str(ENTRY_SCRIPT))

    print(f"[build_backend] Running PyInstaller with {sys.executable}")
    subprocess.run(cmd, cwd=str(BACKEND_DIR), check=True)

    binary_name = f"{APP_NAME}.exe" if sys.platform == "win32" else APP_NAME
    output_binary = DIST_DIR / APP_NAME / binary_name
    if not output_binary.is_file():
        raise SystemExit(f"Expected packaged backend binary was not created: {output_binary}")
    print(f"[build_backend] Built standalone backend: {output_binary}")


if __name__ == "__main__":
    main()
