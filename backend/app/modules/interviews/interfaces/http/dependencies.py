"""FastAPI wiring for the interviews module.

The service is cheap to construct, so it is built per request from shared,
long-lived pieces (repository, provider, settings) held on ``app.state``.
Tests override ``get_interview_repository`` to swap in a fresh store.
"""

from __future__ import annotations

from fastapi import Depends, Request

from app.interfaces.http.dependencies import get_llm_provider, get_settings_dep, get_material_service
from app.application.ports.materials import MaterialReader
from app.modules.interviews.application.create_interview import CreateInterview
from app.core.config import Settings
from app.modules.interviews.domain.repositories.interview import InterviewRepository
from app.modules.interviews.application.interview_service import InterviewService
from app.modules.interviews.application.report_service import ReportService
from app.application.ports.llm import LLMProvider
from app.interfaces.http.dependencies import get_question_bank_service

__all__ = ["get_interview_repository", "get_interview_service", "get_report_service"]


def get_interview_repository(request: Request) -> InterviewRepository:
    return request.state.storage_runtime.interviews


def get_interview_service(
    repository: InterviewRepository = Depends(get_interview_repository),
    llm: LLMProvider = Depends(get_llm_provider),
    settings: Settings = Depends(get_settings_dep),
) -> InterviewService:
    return InterviewService(repository=repository, llm=llm, settings=settings)


def get_report_service(
    repository: InterviewRepository = Depends(get_interview_repository),
    llm: LLMProvider = Depends(get_llm_provider),
    settings: Settings = Depends(get_settings_dep),
) -> ReportService:
    return ReportService(repository=repository, llm=llm, settings=settings)


def get_create_interview(
    service: InterviewService = Depends(get_interview_service),
    materials: MaterialReader = Depends(get_material_service),
    question_banks=Depends(get_question_bank_service),
) -> CreateInterview:
    return CreateInterview(service, materials, question_banks)
