"""Shared FastAPI dependencies.

Providers are built once at startup and stored on ``app.state``; these
accessors are how routers reach them. Tests can override either one via
``app.dependency_overrides`` to inject a fake.
"""

from __future__ import annotations

from fastapi import Request

from app.core.config import Settings
from app.application.ports.llm import LLMProvider
from app.modules.speech.ports import STTProvider, TTSProvider
from app.bootstrap.materials import create_material_service, create_question_bank_service
from app.modules.materials.application.library_service import MaterialService

__all__ = ["get_llm_provider", "get_settings_dep", "get_stt_provider", "get_tts_provider"]


def get_llm_provider(request: Request) -> LLMProvider:
    return request.app.state.llm_provider


def get_stt_provider(request: Request) -> STTProvider:
    return request.app.state.stt_provider


def get_tts_provider(request: Request) -> TTSProvider:
    return request.app.state.tts_provider


def get_settings_dep(request: Request) -> Settings:
    return request.app.state.settings


def get_material_service(request: Request) -> MaterialService:
    return create_material_service(request.state.storage_runtime.materials)


def get_question_bank_service(request: Request):
    return create_question_bank_service(request.state.storage_runtime.question_banks)
