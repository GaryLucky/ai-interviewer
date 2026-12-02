"""SenseVoiceSmall INT8 local transcription tests."""

from __future__ import annotations

import io
import wave
from types import SimpleNamespace

import numpy as np
import pytest

from app.core.config import Settings
from app.modules.speech.infrastructure.local_sensevoice import LocalSenseVoiceSTT


def _settings(**overrides) -> Settings:
    return Settings(
        _env_file=None,
        llm_provider="echo",
        stt_provider="local",
        **overrides,
    )


def test_auto_download_detects_the_extracted_int8_model(monkeypatch, tmp_path) -> None:
    provider = LocalSenseVoiceSTT(_settings())
    provider.model_root = tmp_path
    provider.custom_model_path = False
    provider._use_model_dir(tmp_path / "expected-name")

    def fake_download() -> None:
        extracted = tmp_path / "release-folder"
        extracted.mkdir()
        (extracted / "model.int8.onnx").write_bytes(b"onnx")
        (extracted / "tokens.txt").write_text("token 0\n", encoding="utf-8")

    monkeypatch.setattr(provider, "_download_model", fake_download)

    provider._ensure_model()

    assert provider.model_dir == tmp_path / "release-folder"


def test_browser_audio_is_resampled_to_mono_16khz_float32() -> None:
    source = io.BytesIO()
    with wave.open(source, "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(8_000)
        wav_file.writeframes(np.zeros(8_000, dtype="<i2").tobytes())

    samples = LocalSenseVoiceSTT._decode_audio(source.getvalue())

    assert samples.dtype == np.float32
    assert samples.flags.c_contiguous
    assert samples.shape == (16_000,)


@pytest.mark.asyncio
async def test_transcription_reports_sensevoice_and_duration(monkeypatch, tmp_path) -> None:
    provider = LocalSenseVoiceSTT(
        _settings(sense_voice_model_path=str(tmp_path), stt_language="zh")
    )

    class FakeStream:
        result = SimpleNamespace(text="这是转写结果。")

        def accept_waveform(self, sample_rate: int, samples: np.ndarray) -> None:
            assert sample_rate == 16_000
            assert samples.shape == (32_000,)

    class FakeRecognizer:
        def create_stream(self) -> FakeStream:
            return FakeStream()

        def decode_stream(self, stream: FakeStream) -> None:
            return None

    async def fake_get_recognizer() -> FakeRecognizer:
        return FakeRecognizer()

    monkeypatch.setattr(provider, "_get_recognizer", fake_get_recognizer)
    monkeypatch.setattr(
        provider,
        "_decode_audio",
        lambda audio: np.zeros(32_000, dtype=np.float32),
    )

    result = await provider.transcribe(b"audio")

    assert result.text == "这是转写结果。"
    assert result.provider == "sensevoice_small_int8"
    assert result.language == "zh"
    assert result.duration_seconds == 2.0
