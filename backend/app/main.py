"""FastAPI application factory.

Run locally::

    python -m uvicorn app.main:app --reload
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.interfaces.http.router import api_router
from app.core.config import Settings, get_settings
from app.core.exceptions.handlers import register_exception_handlers
from app.core.middleware.request_id import RequestIdMiddleware
from app.core.middleware.storage_lease import StorageLeaseMiddleware
from app.core.model_config import load_effective_settings
from app.core.voice_config import load_effective_voice_settings
from app.core.storage_config import load_effective_storage_settings
from app.modules.interviews.domain.repositories.interview import InterviewRepository
from app.bootstrap.storage import StorageRuntime, create_storage_runtime
from app.application.ports.llm import LLMProvider
from app.infrastructure.ai.factory import create_llm_provider
from app.modules.speech.infrastructure.factory import create_stt_provider, create_tts_provider
from app.modules.speech.ports import STTProvider, TTSProvider

__all__ = ["app", "apply_model_config", "apply_storage_config", "apply_voice_config", "create_app"]

logger = logging.getLogger(__name__)


async def apply_model_config(app: FastAPI, new_settings: Settings) -> None:
    """Swap the running provider for one built from ``new_settings``.

    This is all it takes to reconfigure the model at runtime, because every
    router reaches the provider through ``get_llm_provider``, which reads
    ``request.app.state`` per request rather than closing over a value at import
    time. No router needs to know this happens.

    Ordering matters: the old provider is closed *after* the new one is in
    place. Closing first would leave a window where a concurrent request reads a
    closed provider — and a request already in flight would have its HTTP client
    torn out from under it.
    """
    previous: LLMProvider = app.state.llm_provider
    app.state.settings = new_settings
    app.state.llm_provider = create_llm_provider(new_settings)
    # The OpenAI-compatible provider holds a persistent httpx client; leaking
    # one per save would accumulate connections for the life of the process.
    await previous.aclose()


async def apply_voice_config(app: FastAPI, new_settings: Settings) -> None:
    """Atomically replace the live text-to-speech provider."""
    previous: TTSProvider = app.state.tts_provider
    replacement = create_tts_provider(new_settings)
    app.state.settings = new_settings
    app.state.tts_provider = replacement
    await previous.aclose()


async def apply_storage_config(app: FastAPI, new_settings: Settings) -> None:
    """Replace session storage; PostgreSQL failures safely yield SQLite."""
    previous: StorageRuntime = app.state.storage_runtime
    replacement = create_storage_runtime(new_settings)
    app.state.settings = new_settings
    _publish_storage(app, replacement)
    previous.retire()


def _publish_storage(app: FastAPI, runtime: StorageRuntime) -> None:
    app.state.storage_runtime = runtime
    # Compatibility aliases for health/configuration introspection.
    app.state.interview_repository = runtime.interviews
    app.state.material_library = runtime.materials


def _configure_logging(settings: Settings) -> None:
    logging.basicConfig(
        level=logging.DEBUG if settings.debug else logging.INFO,
        format="%(asctime)s %(levelname)-8s %(name)s | %(message)s",
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings: Settings = app.state.settings
    app.state.llm_provider: LLMProvider = create_llm_provider(settings)
    app.state.stt_provider: STTProvider = create_stt_provider(settings)
    app.state.tts_provider: TTSProvider = create_tts_provider(settings)
    _publish_storage(app, create_storage_runtime(settings))

    logger.info(
        "Started %s | llm=%s model=%s | stt=%s | tts=%s",
        settings.app_name,
        app.state.llm_provider.name,
        settings.llm_model,
        app.state.stt_provider.name,
        app.state.tts_provider.name,
    )
    if app.state.llm_provider.name == "echo":
        logger.info(
            "LLM_PROVIDER=echo — questions and reports come from preset data. "
            "Set LLM_PROVIDER=anthropic and LLM_API_KEY for real generation."
        )

    try:
        yield
    finally:
        await app.state.llm_provider.aclose()
        await app.state.stt_provider.aclose()
        await app.state.tts_provider.aclose()
        app.state.storage_runtime.retire()


def create_app(settings: Settings | None = None, *, use_config_file: bool = True) -> FastAPI:
    """Build the app.

    ``use_config_file=False`` skips the ``.model-config.json`` overlay, which is
    what tests want: a developer's saved model config must not change test
    behaviour.
    """
    # Keep the pre-overlay settings: "reset to .env" restores exactly this,
    # rather than re-deriving from a fresh Settings() that would lose any
    # model_config_path override and read the wrong file.
    base_settings = settings or get_settings()
    _configure_logging(base_settings)
    settings = (
        load_effective_storage_settings(
            load_effective_voice_settings(load_effective_settings(base_settings))
        )
        if settings is None and use_config_file
        else base_settings
    )

    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        lifespan=lifespan,
    )
    app.state.base_settings = base_settings
    app.state.settings = settings

    app.add_middleware(RequestIdMiddleware)
    app.add_middleware(StorageLeaseMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_origin_regex=settings.cors_origin_regex,
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID"],
    )

    register_exception_handlers(app)
    app.include_router(api_router, prefix=settings.api_prefix)

    @app.get("/health", tags=["meta"])
    async def health() -> dict:
        """Liveness plus the *effective* provider configuration.

        The client reads this to decide whether to offer the record button —
        ``stt`` reports what is actually usable, not what was requested.
        """
        current: Settings = app.state.settings
        repository: InterviewRepository = app.state.interview_repository
        return {
            "status": "ok",
            "app": current.app_name,
            "llm_provider": app.state.llm_provider.name,
            # Lets the client and operators see whether an interview survives
            # a backend restart, rather than inferring it from a lost session.
            "session_storage": repository.storage_name,
            "configured_session_storage": current.session_storage,
            "storage_fallback_reason": repository.fallback_reason,
            # Lets the prepare page hide the "upload a JD screenshot" button
            # up front instead of letting the user pick a file that the
            # configured model cannot read.
            "llm_supports_images": app.state.llm_provider.supports_images,
            "stt_provider": app.state.stt_provider.name,
            "tts_provider": app.state.tts_provider.name,
            "max_answer_seconds": current.max_answer_seconds,
        }

    return app


app = create_app()
