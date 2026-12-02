"""Text-to-speech providers used by the interview question reader."""

from __future__ import annotations

import io
import logging
import os
import re
import tarfile
import threading
import wave
from pathlib import Path

import httpx

from app.core.config import Settings

__all__ = [
    "BrowserTTS",
    "MeloTTS",
    "PiperTTS",
]

logger = logging.getLogger(__name__)

_VOICE_NAME = "zh_CN-huayan-x_low"
_VOICE_BASE_URL = (
    "https://huggingface.co/rhasspy/piper-voices/resolve/main/"
    "zh/zh_CN/huayan/x_low"
)

_MELO_MODEL_NAME = "vits-melo-tts-zh_en"
_MELO_MODEL_URL = (
    "https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/"
    f"{_MELO_MODEL_NAME}.tar.bz2"
)


def _find_melo_model_dir(root: Path) -> Path | None:
    """Find an extracted Melo model without relying on its folder name."""
    if not root.exists():
        return None
    preferred = root / _MELO_MODEL_NAME
    candidates = [preferred]
    candidates.extend(
        path.parent
        for path in sorted(root.rglob("model.onnx"))
        if path.parent != preferred
    )
    for candidate in candidates:
        if all((candidate / name).is_file() for name in ("model.onnx", "lexicon.txt", "tokens.txt")):
            return candidate
    return None
def _prepare_melo_text(text: str) -> str:
    """Make camel-case names and acronyms pronounceable by Melo's lexicon.

    The sherpa-onnx conversion only pronounces English entries present in its
    lexicon. Splitting ``FastAPI`` into ``Fast A P I`` preserves the familiar
    technical pronunciation while allowing each part to be looked up.
    """
    text = re.sub(r"\bC\+\+(?!\w)", "C plus plus", text, flags=re.IGNORECASE)
    text = re.sub(r"\bC#(?!\w)", "C sharp", text, flags=re.IGNORECASE)
    text = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", text)

    def split_acronym(match: re.Match[str]) -> str:
        return " ".join(match.group(0))

    return re.sub(r"\b[A-Z]{2,}\b", split_acronym, text)


class BrowserTTS:
    """Marker provider: the renderer should use Web Speech as a fallback."""

    name = "browser"

    def synthesize(self, text: str) -> bytes:
        raise RuntimeError("Browser TTS does not synthesize on the server")

    async def aclose(self) -> None:
        return None


class MeloTTS:
    """CPU-only MeloTTS Chinese/English voice served through sherpa-onnx."""

    name = "melo"

    def __init__(self, settings: Settings) -> None:
        # app/modules/speech/infrastructure/tts.py -> backend/
        backend_root = Path(__file__).resolve().parents[4]
        configured = Path(settings.tts_model_path) if settings.tts_model_path else None
        if configured and not configured.is_absolute():
            configured = (backend_root / configured).resolve()

        self.custom_model_path = configured is not None
        if configured and configured.suffix == ".onnx":
            self.model_dir = configured.parent
            self.model_path = configured
        else:
            model_root = backend_root / "models" / "tts"
            self.model_dir = configured or _find_melo_model_dir(model_root) or model_root / _MELO_MODEL_NAME
            self.model_path = self.model_dir / "model.onnx"

        self.model_root = backend_root / "models" / "tts"
        self.lexicon_path = self.model_dir / "lexicon.txt"
        self.tokens_path = self.model_dir / "tokens.txt"
        self.dict_dir = self.model_dir / "dict"
        self.speed = settings.tts_speed
        self._tts = None
        self._load_lock = threading.Lock()
        self._synthesis_lock = threading.Lock()

    def _use_model_dir(self, model_dir: Path) -> None:
        self.model_dir = model_dir
        self.model_path = model_dir / "model.onnx"
        self.lexicon_path = model_dir / "lexicon.txt"
        self.tokens_path = model_dir / "tokens.txt"
        self.dict_dir = model_dir / "dict"

    def _download_model(self) -> None:
        self.model_root.mkdir(parents=True, exist_ok=True)
        archive_path = self.model_root / f"{_MELO_MODEL_NAME}.tar.bz2"
        temporary = archive_path.with_suffix(archive_path.suffix + ".part")
        logger.info("Downloading MeloTTS Chinese/English model to %s", self.model_root)
        try:
            with httpx.stream(
                "GET", _MELO_MODEL_URL, follow_redirects=True, timeout=300
            ) as response:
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
                        raise RuntimeError("MeloTTS 模型压缩包包含不安全路径")
                archive.extractall(self.model_root)
        finally:
            if temporary.exists():
                temporary.unlink()
            if archive_path.exists():
                archive_path.unlink()

    def _ensure_model(self) -> None:
        required = (self.model_path, self.lexicon_path, self.tokens_path)
        if not all(path.exists() for path in required) and not self.custom_model_path:
            self._download_model()
            detected = _find_melo_model_dir(self.model_root)
            if detected is not None:
                self._use_model_dir(detected)
            required = (self.model_path, self.lexicon_path, self.tokens_path)
        missing = [str(path) for path in required if not path.exists()]
        if missing:
            if self.custom_model_path:
                raise RuntimeError(
                    "配置的 MeloTTS 模型路径不完整。缺少：" + ", ".join(missing)
                )
            raise RuntimeError(
                "MeloTTS 模型自动下载或识别失败。可以重试，或在语音模型配置中"
                "填写已解压的模型目录。缺少："
                + ", ".join(missing)
            )

    def _get_tts(self):
        if self._tts is not None:
            return self._tts
        with self._load_lock:
            if self._tts is not None:
                return self._tts
            self._ensure_model()
            import sherpa_onnx

            vits = sherpa_onnx.OfflineTtsVitsModelConfig(
                model=str(self.model_path),
                lexicon=str(self.lexicon_path),
                tokens=str(self.tokens_path),
                noise_scale=0.667,
                noise_scale_w=0.8,
                length_scale=1.04,
            )
            model = sherpa_onnx.OfflineTtsModelConfig(
                vits=vits,
                num_threads=max(1, min(4, os.cpu_count() or 1)),
                provider="cpu",
                debug=False,
            )
            rule_fsts = ",".join(
                str(path)
                for path in (self.model_dir / "date.fst", self.model_dir / "number.fst")
                if path.exists()
            )
            config = sherpa_onnx.OfflineTtsConfig(
                model=model,
                rule_fsts=rule_fsts,
                max_num_sentences=1,
                silence_scale=0.25,
            )
            if not config.validate():
                raise RuntimeError("Invalid MeloTTS sherpa-onnx configuration")
            self._tts = sherpa_onnx.OfflineTts(config)
            logger.info("Loaded MeloTTS Chinese/English voice")
            return self._tts

    def synthesize(self, text: str) -> bytes:
        import numpy as np

        tts = self._get_tts()
        with self._synthesis_lock:
            generated = tts.generate(_prepare_melo_text(text), sid=0, speed=self.speed)

        samples = np.asarray(generated.samples, dtype=np.float32)
        pcm = (np.clip(samples, -1.0, 1.0) * 32767).astype("<i2").tobytes()
        audio = io.BytesIO()
        with wave.open(audio, "wb") as wav_file:
            wav_file.setnchannels(1)
            wav_file.setsampwidth(2)
            wav_file.setframerate(generated.sample_rate)
            wav_file.writeframes(pcm)
        return audio.getvalue()

    async def aclose(self) -> None:
        self._tts = None


class PiperTTS:
    """Lazy, CPU-only Piper voice with a locally cached Huayan model."""

    name = "piper"

    def __init__(self, settings: Settings) -> None:
        # app/modules/speech/infrastructure/tts.py -> backend/
        backend_root = Path(__file__).resolve().parents[4]
        configured = Path(settings.tts_model_path) if settings.tts_model_path else None
        self.model_path = configured or backend_root / "models" / "tts" / f"{_VOICE_NAME}.onnx"
        if not self.model_path.is_absolute():
            self.model_path = (backend_root / self.model_path).resolve()
        self.config_path = Path(f"{self.model_path}.json")
        self._voice = None
        self._load_lock = threading.Lock()
        self._synthesis_lock = threading.Lock()

    def _download_file(self, url: str, destination: Path) -> None:
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_suffix(destination.suffix + ".part")
        try:
            with httpx.stream("GET", url, follow_redirects=True, timeout=120) as response:
                response.raise_for_status()
                with temporary.open("wb") as output:
                    for chunk in response.iter_bytes():
                        output.write(chunk)
            os.replace(temporary, destination)
        finally:
            if temporary.exists():
                temporary.unlink()

    def _ensure_model(self) -> None:
        if not self.model_path.exists():
            logger.info("Downloading Piper voice %s (one-time setup)", _VOICE_NAME)
            self._download_file(
                f"{_VOICE_BASE_URL}/{_VOICE_NAME}.onnx",
                self.model_path,
            )
        if not self.config_path.exists():
            self._download_file(
                f"{_VOICE_BASE_URL}/{_VOICE_NAME}.onnx.json",
                self.config_path,
            )

    def _get_voice(self):
        if self._voice is not None:
            return self._voice
        with self._load_lock:
            if self._voice is not None:
                return self._voice
            self._ensure_model()
            from piper import PiperVoice

            self._voice = PiperVoice.load(self.model_path)
            logger.info("Loaded Piper TTS voice %s", _VOICE_NAME)
            return self._voice

    def synthesize(self, text: str) -> bytes:
        from piper import SynthesisConfig

        voice = self._get_voice()
        # Huayan sounds less rushed with a small slowdown. Slightly higher
        # noise values add prosodic variation without making words unstable.
        config = SynthesisConfig(
            length_scale=1.08,
            noise_scale=0.74,
            noise_w_scale=0.86,
            normalize_audio=True,
            volume=0.95,
        )
        audio = io.BytesIO()
        # Piper/ONNX sessions are not guaranteed to be re-entrant.
        with self._synthesis_lock, wave.open(audio, "wb") as wav_file:
            voice.synthesize_wav(text, wav_file, syn_config=config)
        return audio.getvalue()

    async def aclose(self) -> None:
        self._voice = None
