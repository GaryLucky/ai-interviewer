"""Resume upload/extraction endpoint.

Stateless: extraction returns text to the client and stores no uploaded file.
The extracted text is later carried into the persisted interview session.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, UploadFile
from starlette.concurrency import run_in_threadpool

from app.core.config import Settings
from app.core.exceptions import InvalidRequestError
from app.interfaces.http.dependencies import get_settings_dep
from app.modules.resumes.interfaces.http.schemas import ExtractResponse
from app.infrastructure.utils.extract import SUPPORTED_EXTENSIONS, extract_text

__all__ = ["router"]

router = APIRouter(prefix="/resumes", tags=["resumes"])


@router.post("/extract", response_model=ExtractResponse)
async def extract_resume(
    file: UploadFile = File(...),
    settings: Settings = Depends(get_settings_dep),
) -> ExtractResponse:
    """Extract text from an uploaded PDF / DOCX / TXT resume."""
    # Read with a hard ceiling so a large upload cannot exhaust memory.
    data = await file.read(settings.max_upload_bytes + 1)
    if len(data) > settings.max_upload_bytes:
        raise InvalidRequestError(
            f"文件超过 {settings.max_upload_bytes // (1024 * 1024)}MB 上限，请改用粘贴。",
            details={"max_bytes": settings.max_upload_bytes},
        )

    result = await run_in_threadpool(extract_text, data, file.filename or "")
    return ExtractResponse(
        text=result.text,
        warnings=result.warnings,
        filename=file.filename or "",
        character_count=len(result.text),
        needs_manual_input=result.is_empty,
    )


@router.get("/formats")
async def supported_formats() -> dict:
    """Accepted extensions, so the file picker and UI copy stay in sync."""
    return {
        "extensions": list(SUPPORTED_EXTENSIONS),
        "accept": ",".join(SUPPORTED_EXTENSIONS),
    }
