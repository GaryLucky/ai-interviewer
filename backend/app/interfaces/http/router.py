"""Aggregates every module router under one prefix.

Adding a module means adding one entry here — nothing else in the app needs
to know the route layout.
"""

from __future__ import annotations

from fastapi import APIRouter

from app.modules.interviews.interfaces.http.router import router as interviews_router
from app.modules.interviews.interfaces.http.report_router import router as reports_router
from app.modules.materials.interfaces.http.router import router as materials_router
from app.modules.materials.interfaces.http.library_router import router as library_router
from app.modules.materials.interfaces.http.question_bank_router import router as question_bank_router
from app.modules.resumes.interfaces.http.router import router as resumes_router
from app.modules.settings.interfaces.http.router import router as settings_router
from app.modules.speech.interfaces.http.router import router as speech_router

__all__ = ["api_router"]

api_router = APIRouter()
api_router.include_router(materials_router)
api_router.include_router(library_router)
api_router.include_router(question_bank_router)
api_router.include_router(resumes_router)
api_router.include_router(interviews_router)
api_router.include_router(reports_router)
api_router.include_router(settings_router)
api_router.include_router(speech_router)
