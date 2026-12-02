"""Read a job description out of an image.

Spec §F1 lets the user paste the JD; a screenshot is how most people actually
have it, so this accepts an image and turns it into text once, up front.

Deliberately shaped as "image in, text out" rather than multimodal interview
prompts: the interview loop (question generation, follow-up routing, the
report) stays text-only, so adding vision here required no change to those
prompts and no provider needs multimodal messages mid-interview.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, UploadFile

from app.interfaces.http.dependencies import get_llm_provider, get_settings_dep
from app.application.ports.llm import LLMProvider
from app.core.config import Settings
from app.core.exceptions import InvalidRequestError
from app.modules.materials.application.image_text_service import ImageTextService
from app.modules.materials.interfaces.http.schemas import ImageTextResponse

__all__ = ["router"]

router = APIRouter(prefix="/materials", tags=["materials"])

#: The model only sees bytes, so the media type has to be determined here.
#: Magic bytes rather than the file extension or the browser-supplied
#: Content-Type, both of which are trivially wrong or spoofed.
_MAGIC_TYPES: tuple[tuple[bytes, str], ...] = (
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"GIF87a", "image/gif"),
    (b"GIF89a", "image/gif"),
)

def _detect_media_type(data: bytes) -> str | None:
    for magic, media_type in _MAGIC_TYPES:
        if data.startswith(magic):
            return media_type
    # WEBP is RIFF....WEBP — the marker sits at a fixed offset, not the start.
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def _service(
    llm: LLMProvider = Depends(get_llm_provider),
    settings: Settings = Depends(get_settings_dep),
) -> ImageTextService:
    return ImageTextService(llm=llm, model=settings.llm_model)


@router.post("/extract-image", response_model=ImageTextResponse)
async def extract_image_text(
    file: UploadFile = File(...),
    settings: Settings = Depends(get_settings_dep),
    service: ImageTextService = Depends(_service),
) -> ImageTextResponse:
    """Extract JD text from a screenshot."""
    data = await file.read(settings.max_upload_bytes + 1)
    if len(data) > settings.max_upload_bytes:
        raise InvalidRequestError(
            f"图片超过 {settings.max_upload_bytes // (1024 * 1024)}MB 上限，请压缩后重试。",
            details={"max_bytes": settings.max_upload_bytes},
        )
    if not data:
        raise InvalidRequestError("上传的图片是空的。")

    media_type = _detect_media_type(data)
    if media_type is None:
        raise InvalidRequestError(
            "这个文件不是可识别的图片格式。支持 PNG、JPEG、WEBP、GIF，"
            "也可以直接粘贴 JD 文本。",
            details={"supported": ["image/png", "image/jpeg", "image/webp", "image/gif"]},
        )

    text = await service.extract(data, media_type=media_type)
    warnings: list[str] = []
    if not text:
        warnings.append("没有从图片里识别到文字，请换一张更清晰的截图，或直接粘贴 JD 文本。")

    return ImageTextResponse(
        text=text,
        warnings=warnings,
        filename=file.filename or "",
        character_count=len(text),
        needs_manual_input=not text,
        model=settings.llm_model,
    )
