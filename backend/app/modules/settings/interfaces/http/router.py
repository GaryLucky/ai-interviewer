"""HTTP surface for the in-app model configuration.

Saving takes effect immediately — no restart. The swap itself lives in
``app.main.apply_model_config`` so the ordering guarantee ("validate, then
replace, then close the old one") is in one place rather than spread across
handlers.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response
from starlette.concurrency import run_in_threadpool

from app.core.config import Settings
from app.core.exceptions import InvalidRequestError, NotAvailableError
from app.core.model_config import load_effective_settings
from app.core.voice_config import load_effective_voice_settings
from app.core.storage_config import load_effective_storage_settings
from app.modules.speech.infrastructure.factory import create_tts_provider
from app.infrastructure.ai.factory import create_llm_provider
from app.interfaces.http.dependencies import get_settings_dep
from app.modules.settings.interfaces.http.schemas import (
    ModelConfigResponse,
    ModelConfigUpdate,
    TestResult,
)
from app.modules.settings.application.service import ModelConfigService
from app.modules.settings.interfaces.http.voice_schemas import (
    VoiceConfigResponse,
    VoiceConfigUpdate,
    VoicePreviewRequest,
)
from app.modules.settings.application.voice_service import VoiceConfigService
from app.modules.settings.application.storage_service import StorageConfigService
from app.modules.settings.interfaces.http.storage_schemas import (
    StorageConfigResponse,
    StorageConfigUpdate,
)

__all__ = ["router"]

router = APIRouter(prefix="/settings", tags=["settings"])


def _service(settings: Settings = Depends(get_settings_dep)) -> ModelConfigService:
    return ModelConfigService(settings, create_llm_provider)


def _current(request: Request) -> ModelConfigService:
    """A service bound to the settings in effect *right now*.

    Needed after a swap: the injected ``_service`` was resolved from
    ``app.state`` before the handler ran, so describing the change through it
    reports what was configured a moment ago, not what was just applied.
    """
    return ModelConfigService(request.app.state.settings, create_llm_provider)


def _voice_service(settings: Settings = Depends(get_settings_dep)) -> VoiceConfigService:
    return VoiceConfigService(settings)


def _current_voice(request: Request) -> VoiceConfigService:
    return VoiceConfigService(request.app.state.settings)


def _storage_service(settings: Settings = Depends(get_settings_dep)) -> StorageConfigService:
    return StorageConfigService(settings)


def _storage_response(request: Request) -> StorageConfigResponse:
    return StorageConfigService(request.app.state.settings).describe(
        request.app.state.interview_repository
    )


@router.get("/model", response_model=ModelConfigResponse)
async def read_model_config(
    service: ModelConfigService = Depends(_service),
) -> ModelConfigResponse:
    """Current effective model configuration. The API key is never included."""
    return service.describe()


@router.put("/model", response_model=ModelConfigResponse)
async def update_model_config(
    payload: ModelConfigUpdate,
    request: Request,
    service: ModelConfigService = Depends(_service),
) -> ModelConfigResponse:
    """Persist and apply a new model configuration.

    Everything is validated and written *before* the running provider is
    touched, so a rejected update leaves the app working on its previous
    configuration rather than broken.
    """
    # Imported here rather than at module scope: `app.main` imports the router
    # aggregate, so a top-level import would be circular.
    from app.main import apply_model_config

    candidate, overlay = service.build_candidate(payload)
    service.persist(overlay)
    await apply_model_config(request.app, candidate)

    return _current(request).describe()


@router.post("/model/test", response_model=TestResult)
async def test_model_config(
    payload: ModelConfigUpdate,
    service: ModelConfigService = Depends(_service),
) -> TestResult:
    """Probe a configuration without saving it.

    Useful before committing: this upstream periodically swallows requests and
    answers nothing, so being able to see "connection ok, 3.2s" — or the exact
    failure — is far better than discovering it halfway through an interview.
    """
    return await service.test(payload)


@router.delete("/model", response_model=ModelConfigResponse)
async def reset_model_config(
    request: Request,
    service: ModelConfigService = Depends(_service),
) -> ModelConfigResponse:
    """Discard the saved configuration and fall back to ``.env``."""
    from app.main import apply_model_config

    service.clear()
    candidate = load_effective_storage_settings(
        load_effective_voice_settings(request.app.state.base_settings)
    )
    await apply_model_config(request.app, candidate)

    return _current(request).describe()


@router.get("/voice", response_model=VoiceConfigResponse)
async def read_voice_config(
    service: VoiceConfigService = Depends(_voice_service),
) -> VoiceConfigResponse:
    return service.describe()


@router.put("/voice", response_model=VoiceConfigResponse)
async def update_voice_config(
    payload: VoiceConfigUpdate,
    request: Request,
    service: VoiceConfigService = Depends(_voice_service),
) -> VoiceConfigResponse:
    from app.main import apply_voice_config

    candidate, overlay = service.build_candidate(payload)
    service.persist(overlay)
    await apply_voice_config(request.app, candidate)
    return _current_voice(request).describe()


@router.get("/storage", response_model=StorageConfigResponse)
async def read_storage_config(request: Request) -> StorageConfigResponse:
    return _storage_response(request)


@router.put("/storage", response_model=StorageConfigResponse)
async def update_storage_config(
    payload: StorageConfigUpdate,
    request: Request,
    service: StorageConfigService = Depends(_storage_service),
) -> StorageConfigResponse:
    from app.main import apply_storage_config

    candidate, overlay = service.build_candidate(payload)
    service.persist(overlay)
    await apply_storage_config(request.app, candidate)
    return _storage_response(request)


@router.delete("/storage", response_model=StorageConfigResponse)
async def reset_storage_config(
    request: Request,
    service: StorageConfigService = Depends(_storage_service),
) -> StorageConfigResponse:
    from app.main import apply_storage_config

    service.clear()
    candidate = load_effective_voice_settings(
        load_effective_settings(request.app.state.base_settings)
    )
    await apply_storage_config(request.app, candidate)
    return _storage_response(request)


@router.post("/voice/preview")
async def preview_voice(
    payload: VoicePreviewRequest,
    request: Request,
    service: VoiceConfigService = Depends(_voice_service),
) -> Response:
    # Preview pending values without persisting or replacing the live provider.
    candidate, _ = service.build_candidate(payload.config)
    provider = create_tts_provider(candidate)
    if provider.name == "browser":
        raise NotAvailableError("系统语音请保存后在面试中试听。")
    try:
        audio = await run_in_threadpool(provider.synthesize, payload.text)
    except Exception as exc:
        raise InvalidRequestError(f"语音试听失败：{exc}") from exc
    finally:
        await provider.aclose()
    return Response(content=audio, media_type="audio/wav", headers={"Cache-Control": "no-store"})


@router.delete("/voice", response_model=VoiceConfigResponse)
async def reset_voice_config(
    request: Request,
    service: VoiceConfigService = Depends(_voice_service),
) -> VoiceConfigResponse:
    from app.main import apply_voice_config

    service.clear()
    # Preserve the independently saved LLM overlay while reverting voice to
    # backend/.env.
    candidate = load_effective_storage_settings(
        load_effective_settings(request.app.state.base_settings)
    )
    await apply_voice_config(request.app, candidate)
    return _current_voice(request).describe()
