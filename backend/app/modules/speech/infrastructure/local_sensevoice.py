"""Local speech recognition with SenseVoiceSmall INT8 and sherpa-onnx."""

from __future__ import annotations

import asyncio
import io
import logging
import os
import tarfile
import threading
from pathlib import Path
from typing import Any

import av
import httpx
import numpy as np
import sherpa_onnx

from app.core.config import Settings
from app.core.exceptions import UpstreamError
from app.modules.speech.ports import STTUnavailableError, TranscriptionResult

__all__ = ["LocalSenseVoiceSTT"]

logger = logging.getLogger(__name__)

_SAMPLE_RATE = 16_000
_MODEL_NAME = "sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2025-09-09"
_MODEL_URL = (
    "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/"
    f"{_MODEL_NAME}.tar.bz2"
)


def _find_model_dir(root: Path) -> Path | None:
    if not root.exists():
        return None
    preferred = root / _MODEL_NAME
    candidates = [preferred]
    candidates.extend(
        path.parent
        for path in sorted(root.rglob("model.int8.onnx"))
        if path.parent != preferred
    )
    for candidate in candidates:
        if (candidate / "model.int8.onnx").is_file() and (candidate / "tokens.txt").is_file():
            return candidate
    return None


class LocalSenseVoiceSTT:
    """CPU-only multilingual offline recognizer optimized for interview audio."""

    name = "sensevoice_small_int8"

    def __init__(self, settings: Settings) -> None:
        # app/modules/speech/infrastructure/local_sensevoice.py -> backend/
        backend_root = Path(__file__).resolve().parents[4]
        self.model_root = backend_root / "models" / "stt"
        configured = (
            Path(settings.sense_voice_model_path).expanduser()
            if settings.sense_voice_model_path
            else None
        )
        if configured is not None and not configured.is_absolute():
            configured = (backend_root / configured).resolve()
        self.custom_model_path = configured is not None

        if configured is not None and configured.suffix == ".onnx":
            self.model_dir = configured.parent
            self.model_path = configured
        else:
            self.model_dir = configured or _find_model_dir(self.model_root) or self.model_root / _MODEL_NAME
            self.model_path = self.model_dir / "model.int8.onnx"
        self.tokens_path = self.model_dir / "tokens.txt"

        language = (settings.stt_language or "auto").lower()
        self.language = language if language in {"auto", "zh", "en", "ja", "ko", "yue"} else "auto"
        self.num_threads = settings.sense_voice_num_threads
        self._recognizer: Any | None = None
        self._load_lock = asyncio.Lock()
        self._recognition_lock = threading.Lock()

    def _use_model_dir(self, model_dir: Path) -> None:
        self.model_dir = model_dir
        self.model_path = model_dir / "model.int8.onnx"
        self.tokens_path = model_dir / "tokens.txt"

    def _download_model(self) -> None:
        self.model_root.mkdir(parents=True, exist_ok=True)
        archive_path = self.model_root / f"{_MODEL_NAME}.tar.bz2"
        temporary = archive_path.with_suffix(archive_path.suffix + ".part")
        logger.info("Downloading SenseVoiceSmall INT8 model to %s", self.model_root)
        try:
            with httpx.stream("GET", _MODEL_URL, follow_redirects=True, timeout=300) as response:
                response.raise_for_status()
                with temporary.open("wb") as output:
                    for chunk in response.iter_bytes():
                        output.write(chunk)
            os.replace(temporary, archive_path)

            with tarfile.open(archive_path, "r:bz2") as archive:
                root = self.model_root.resolve()
                for member in archive.getmembers():
                    target = (self.model_root / member.name).resolve()
                    if member.issym() or member.islnk() or (
                        target != root and root not in target.parents
                    ):
                        raise RuntimeError("SenseVoice 模型压缩包包含不安全路径")
                archive.extractall(self.model_root)
        finally:
            temporary.unlink(missing_ok=True)
            archive_path.unlink(missing_ok=True)

    def _ensure_model(self) -> None:
        if self.model_path.is_file() and self.tokens_path.is_file():
            return
        if self.custom_model_path:
            raise STTUnavailableError(
                "配置的 SenseVoiceSmall INT8 模型路径不完整，需要 model.int8.onnx 和 tokens.txt"
            )

        self._download_model()
        detected = _find_model_dir(self.model_root)
        if detected is not None:
            self._use_model_dir(detected)
        if not self.model_path.is_file() or not self.tokens_path.is_file():
            raise STTUnavailableError("SenseVoiceSmall INT8 模型自动下载或识别失败")

    def _load_recognizer(self):
        self._ensure_model()
        logger.info(
            "Loading SenseVoiceSmall INT8 model from %s with %d CPU threads",
            self.model_dir,
            self.num_threads,
        )
        return sherpa_onnx.OfflineRecognizer.from_sense_voice(
            model=str(self.model_path),
            tokens=str(self.tokens_path),
            num_threads=self.num_threads,
            sample_rate=_SAMPLE_RATE,
            feature_dim=80,
            decoding_method="greedy_search",
            provider="cpu",
            language=self.language,
            use_itn=True,
            debug=False,
        )

    async def _get_recognizer(self):
        if self._recognizer is not None:
            return self._recognizer
        async with self._load_lock:
            if self._recognizer is None:
                try:
                    self._recognizer = await asyncio.to_thread(self._load_recognizer)
                except STTUnavailableError:
                    raise
                except Exception as exc:
                    raise STTUnavailableError(
                        f"加载 SenseVoiceSmall INT8 失败：{exc}"
                    ) from exc
        return self._recognizer

    @staticmethod
    def _decode_audio(audio: bytes) -> np.ndarray:
        chunks: list[np.ndarray] = []
        with av.open(io.BytesIO(audio), mode="r") as container:
            if not container.streams.audio:
                raise ValueError("上传文件中没有音轨")
            resampler = av.AudioResampler(format="fltp", layout="mono", rate=_SAMPLE_RATE)
            for frame in container.decode(audio=0):
                for resampled in resampler.resample(frame):
                    chunks.append(resampled.to_ndarray().reshape(-1).astype(np.float32, copy=False))
            for resampled in resampler.resample(None):
                chunks.append(resampled.to_ndarray().reshape(-1).astype(np.float32, copy=False))
        if not chunks:
            return np.empty(0, dtype=np.float32)
        return np.ascontiguousarray(np.concatenate(chunks), dtype=np.float32)

    def _recognize(self, recognizer: Any, samples: np.ndarray) -> str:
        with self._recognition_lock:
            stream = recognizer.create_stream()
            stream.accept_waveform(_SAMPLE_RATE, samples)
            recognizer.decode_stream(stream)
            result = stream.result
        return str(getattr(result, "text", result)).strip()

    async def transcribe(
        self,
        audio: bytes,
        *,
        filename: str = "answer.webm",
        content_type: str = "audio/webm",
    ) -> TranscriptionResult:
        del filename, content_type
        recognizer = await self._get_recognizer()
        try:
            samples = await asyncio.to_thread(self._decode_audio, audio)
            if samples.size == 0:
                return TranscriptionResult(
                    text="", provider=self.name, language=self.language, duration_seconds=0.0
                )
            text = await asyncio.to_thread(self._recognize, recognizer, samples)
        except Exception as exc:
            raise UpstreamError(f"SenseVoice 语音转写失败：{exc}") from exc

        return TranscriptionResult(
            text=text,
            provider=self.name,
            language=self.language,
            duration_seconds=float(samples.size / _SAMPLE_RATE),
        )

    async def aclose(self) -> None:
        self._recognizer = None
