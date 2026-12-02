"""Application settings.

Everything that differs between machines is read from the environment or
``backend/.env`` — no absolute paths, no hardcoded hostnames, no secrets in
source. ``.env.example`` documents every key.

Defaults are chosen so the app starts and demos with **zero configuration**:
``LLM_PROVIDER=echo`` needs no API key, and the STT layer degrades to
typed-only input if its optional dependency is missing.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

__all__ = ["Settings", "get_settings"]

LLMProviderName = Literal["echo", "anthropic", "deepseek", "openai", "openai_compatible"]
STTProviderName = Literal["local", "openai_compatible", "disabled"]
TTSProviderName = Literal["melo", "piper", "browser"]
SessionStorage = Literal["sqlite", "postgres"]

#: Providers that speak the OpenAI chat-completions protocol and are served by
#: the LangChain adapter. `openai` and `openai_compatible` are the same code
#: path; they differ only in whether a default base URL is supplied.
OPENAI_COMPATIBLE_PROVIDERS: tuple[str, ...] = ("deepseek", "openai", "openai_compatible")

#: Per-provider defaults, applied when the matching env var is left empty so
#: that switching LLM_PROVIDER alone is enough to get a working setup.
#:
#: `openai` deliberately has no default *model*: the set of valid model names
#: changes faster than this file will, and guessing one that has been retired
#: produces a confusing 404 instead of a clear "enter a model" message. Its
#: base URL is safe to fix, though.
_PROVIDER_DEFAULTS: dict[str, dict[str, str]] = {
    "anthropic": {"model": "claude-opus-5", "base_url": ""},
    "deepseek": {"model": "deepseek-flash", "base_url": "https://api.deepseek.com/v1"},
    "openai": {"model": "", "base_url": "https://api.openai.com/v1"},
    "openai_compatible": {"model": "", "base_url": ""},
    "echo": {"model": "echo", "base_url": ""},
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "backend/.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "AI 面试官"
    debug: bool = False

    # ------------------------------------------------------------------
    # LLM
    # ------------------------------------------------------------------
    #: "echo" runs the whole flow offline with preset questions — good for
    #: demos and tests. "anthropic" uses the Claude SDK; "deepseek" and
    #: "openai_compatible" both use the OpenAI-compatible client (they differ
    #: only in the default base URL).
    llm_provider: LLMProviderName = "echo"
    #: Empty means "use the provider's default model" — see _PROVIDER_DEFAULTS.
    llm_model: str = ""
    #: Cheaper model for the follow-up routing decision. Empty means "reuse
    #: llm_model". Set this if routing latency or cost becomes a problem.
    llm_model_fast: str = ""
    llm_api_key: str = ""
    #: Point at a proxy or gateway without touching code. Empty means "use the
    #: provider's default".
    llm_base_url: str = ""
    #: Wall-clock ceiling for ONE attempt.
    #:
    #: Measured on DeepSeek: successful calls take 2-12s, but during a degraded
    #: period roughly half of all requests are *swallowed* — accepted and then
    #: never answered, with no status, no headers and no body. That mode is
    #: bounded only by this timeout, so it is the dominant term in how long the
    #: user waits. It was 75s, which made a single swallowed attempt cost more
    #: than the whole rest of the interview; 25s is still 2x the slow end of a
    #: successful call.
    llm_request_timeout_seconds: float = 25.0
    #: Fallback for providers whose API exposes a default reasoning level.
    llm_default_effort: str = "high"
    #: Attempt budget. This is the lever that makes a flaky upstream usable: at
    #: a ~50% swallow rate, 2 attempts leaves a 25% failure rate and 5 leaves
    #: about 3%. Raised from 2 for exactly that reason.
    #:
    #: Worst case the user can be left waiting is roughly
    #: `timeout x attempts + backoff`; keep that under the renderer's
    #: per-request ceiling (see `desktop/src/lib/api/client.ts`) so the client
    #: never abandons a request the backend is still legitimately retrying.
    llm_max_attempts: int = 5
    #: Avoid repeatedly waiting on DeepSeek's queue after an interactive
    #: question has exhausted its deadline. Local questions are used meanwhile.
    llm_question_cooldown_seconds: float = 120.0
    #: Manual override for whether the configured model accepts image input.
    #: None means "work it out from the provider and model name" — see
    #: `app/infrastructure/ai/capabilities.py`. Set it when the app guesses
    #: wrong for a model it has not seen.
    llm_supports_images: bool | None = None

    #: Where the in-app model configuration is persisted. Empty means the
    #: default location next to this package. Gitignored; see `model_config.py`.
    model_config_path: str = ""
    storage_config_path: str = ""
    #: Voice settings saved by the in-app form. Kept separate from LLM config
    #: so either section can be reset independently.
    voice_config_path: str = ""

    # ------------------------------------------------------------------
    # Speech
    # ------------------------------------------------------------------
    #: "local" uses SenseVoiceSmall INT8 through sherpa-onnx,
    #: otherwise the app logs a warning and falls back to "disabled".
    #: "openai_compatible" forwards audio to any /v1/audio/transcriptions
    #: endpoint (whisper.cpp server, Groq, OpenAI, ...).
    #: "disabled" keeps typed answers as the only input path.
    stt_provider: STTProviderName = "local"
    stt_base_url: str = ""
    stt_api_key: str = ""
    stt_model: str = "whisper-1"
    stt_language: str = "zh"
    stt_timeout_seconds: float = 120.0

    #: Empty downloads the official INT8 model into backend/models/stt and
    #: detects it automatically. A custom path may be a model directory or
    #: the model.int8.onnx file itself.
    sense_voice_model_path: str = ""
    sense_voice_num_threads: int = Field(default=4, ge=1, le=16)

    #: Melo uses sherpa-onnx's 44.1 kHz Chinese/English model. Piper remains an
    #: optional lightweight fallback, and browser uses system speech.
    tts_provider: TTSProviderName = "melo"
    #: Empty uses the provider's model under backend/models/tts. Melo accepts a
    #: model directory; Piper accepts its .onnx path. Relative paths are
    #: resolved from the backend directory.
    tts_model_path: str = ""
    #: MeloTTS playback rate. 1.0 is the model's natural speed; larger values
    #: speak faster. Piper and browser speech currently ignore this setting.
    tts_speed: float = Field(default=1.0, ge=0.5, le=2.0)
    #: Reject oversized uploads early rather than buffering them in memory.
    max_upload_bytes: int = 25 * 1024 * 1024

    # ------------------------------------------------------------------
    # Interview behaviour
    # ------------------------------------------------------------------
    #: Follow-ups count toward the question total (per spec §4.2), so they must
    #: be capped or the model can overshoot the user's chosen budget.
    max_followups_per_question: int = 1
    #: Grace period after the countdown expires, per spec §4.2.
    overrun_grace_seconds: int = 60
    #: How long before the deadline to warn the user.
    time_warning_seconds: int = 60
    #: Single recording cap, per spec §4.2.
    max_answer_seconds: int = 120
    #: Client/server clock skew tolerated when the client reports the moment
    #: question 1 actually started playing.
    clock_skew_tolerance_seconds: int = 120

    #: SQLite is durable and zero-config. PostgreSQL is optional and falls
    #: back to SQLite when it is not deployed or cannot be reached.
    session_storage: SessionStorage = "sqlite"
    #: PostgreSQL connection string, e.g.
    #: postgresql://ai_interviewer:<password>@127.0.0.1:5432/ai_interviewer
    database_url: str = ""
    #: Optional Docker environment file used to assemble a local PostgreSQL
    #: URL when ``database_url`` is empty. Empty auto-detects ``infra/.env``.
    postgres_env_path: str = ""
    #: Relative paths are resolved from ``backend/``.
    sqlite_database_path: str = "data/ai-interviewer.sqlite3"
    #: Sessions are dropped after this long, in both storage modes. TTL keeps
    #: a long-running server from growing forever.
    session_ttl_minutes: int = 180
    #: Finished sessions are useful as report history and therefore live much
    #: longer than abandoned/in-flight sessions.
    history_retention_days: int = 365

    # ------------------------------------------------------------------
    # HTTP
    # ------------------------------------------------------------------
    #: Comma-separated exact origins, for the browser dev server.
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:5174,http://127.0.0.1:5174"
    #: The packaged Electron renderer loads over a custom `app://` scheme, so
    #: its Origin is `app://<host>` — currently `app://bundle`. That value is
    #: defined by the main process's loadURL, so hardcoding one here silently
    #: breaks CORS the moment either side changes: the server still answers
    #: 200 (it appears in the access log) while the browser discards the
    #: response, and the UI reports "cannot reach the backend".
    #:
    #: Matching the scheme is safe: only this app's main process can serve
    #: `app://`, and page JavaScript cannot forge an Origin header.
    cors_origin_regex: str = r"app://.*"
    api_prefix: str = "/api/v1"

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def effective_fast_model(self) -> str:
        return self.llm_model_fast or self.llm_model

    @model_validator(mode="after")
    def _apply_provider_defaults(self) -> "Settings":
        defaults = _PROVIDER_DEFAULTS.get(self.llm_provider, {})
        if not self.llm_model:
            self.llm_model = defaults.get("model", "")
        if not self.llm_base_url:
            self.llm_base_url = defaults.get("base_url", "")
        return self

    @model_validator(mode="after")
    def _check_provider_credentials(self) -> "Settings":
        if self.llm_provider != "echo" and not self.llm_api_key:
            raise ValueError(
                f"LLM_PROVIDER={self.llm_provider} requires LLM_API_KEY to be set. "
                "Use LLM_PROVIDER=echo to run without an API key."
            )
        if self.llm_provider == "openai_compatible" and not self.llm_base_url:
            raise ValueError(
                "LLM_PROVIDER=openai_compatible requires LLM_BASE_URL to be set."
            )
        if self.llm_provider != "echo" and not self.llm_model:
            raise ValueError(
                f"LLM_PROVIDER={self.llm_provider} requires LLM_MODEL to be set."
            )
        if self.stt_provider == "openai_compatible" and not self.stt_base_url:
            raise ValueError("STT_PROVIDER=openai_compatible requires STT_BASE_URL to be set.")
        return self


@lru_cache
def get_settings() -> Settings:
    """Cached settings accessor. Use as a FastAPI dependency."""
    return Settings()
