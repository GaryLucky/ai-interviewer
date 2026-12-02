"""Focused tests for local speech synthesis selection and normalization."""

from __future__ import annotations

import builtins
from types import SimpleNamespace

import numpy as np
import pytest

from app.core.config import Settings
from app.modules.speech.infrastructure.factory import create_tts_provider
from app.modules.speech.infrastructure.tts import (
    BrowserTTS,
    MeloTTS,
    _prepare_melo_text,
)


def test_melo_splits_camel_case_and_acronyms_for_english_lexicon() -> None:
    text = _prepare_melo_text("用 FastAPI 和 React 设计 REST API")

    assert text == "用 Fast A P I 和 React 设计 R E S T A P I"


def test_melo_expands_common_programming_language_symbols() -> None:
    text = _prepare_melo_text("比较 C++、C# 和 Python")

    assert text == "比较 C plus plus、C sharp 和 Python"


def test_melo_auto_downloads_and_detects_the_extracted_directory(monkeypatch, tmp_path) -> None:
    provider = MeloTTS(
        Settings(
            _env_file=None,
            llm_provider="echo",
            stt_provider="disabled",
            tts_provider="melo",
        )
    )
    provider.model_root = tmp_path
    provider.custom_model_path = False
    provider._use_model_dir(tmp_path / "expected-name")

    def fake_download() -> None:
        extracted = tmp_path / "archive-chosen-folder"
        extracted.mkdir()
        for name in ("model.onnx", "lexicon.txt", "tokens.txt"):
            (extracted / name).write_text("test", encoding="utf-8")

    monkeypatch.setattr(provider, "_download_model", fake_download)

    provider._ensure_model()

    assert provider.model_dir == tmp_path / "archive-chosen-folder"


def test_melo_reports_an_incomplete_custom_model_path(tmp_path) -> None:
    provider = MeloTTS(
        Settings(
            _env_file=None,
            llm_provider="echo",
            stt_provider="disabled",
            tts_provider="melo",
            tts_model_path=str(tmp_path / "missing-model"),
        )
    )

    with pytest.raises(RuntimeError, match="配置的 MeloTTS 模型路径不完整"):
        provider._ensure_model()

    assert not (tmp_path / "missing-model").exists()


def test_melo_uses_the_configured_speed(monkeypatch, tmp_path) -> None:
    provider = MeloTTS(
        Settings(
            _env_file=None,
            llm_provider="echo",
            stt_provider="disabled",
            tts_provider="melo",
            tts_model_path=str(tmp_path),
            tts_speed=1.35,
        )
    )
    calls: list[dict[str, object]] = []

    class FakeTts:
        def generate(self, text: str, **kwargs):
            calls.append({"text": text, **kwargs})
            return SimpleNamespace(samples=np.zeros(32, dtype=np.float32), sample_rate=22050)

    monkeypatch.setattr(provider, "_get_tts", lambda: FakeTts())

    audio = provider.synthesize("测试 FastAPI")

    assert audio.startswith(b"RIFF")
    assert calls == [{"text": "测试 Fast A P I", "sid": 0, "speed": 1.35}]


@pytest.mark.parametrize(
    ("provider_name", "missing_module"),
    [("melo", "sherpa_onnx"), ("piper", "piper")],
)
def test_missing_local_tts_dependency_falls_back_to_browser(
    provider_name: str,
    missing_module: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A partial install must leave interviews usable through Web Speech."""
    real_import = builtins.__import__

    def import_without_optional_dependency(name: str, *args, **kwargs):
        if name == missing_module:
            raise ImportError(f"{missing_module} intentionally unavailable")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", import_without_optional_dependency)
    settings = Settings(
        _env_file=None,
        llm_provider="echo",
        stt_provider="disabled",
        tts_provider=provider_name,
    )

    assert isinstance(create_tts_provider(settings), BrowserTTS)
