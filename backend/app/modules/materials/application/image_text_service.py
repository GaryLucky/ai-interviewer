"""Application workflow for extracting job-description text from an image."""

from __future__ import annotations

from app.application.ports.llm import LLMError, LLMProvider
from app.core.exceptions import NotAvailableError, UpstreamError

__all__ = ["ImageTextService"]

_INSTRUCTION = (
    "这是一张岗位 JD（招聘要求）的截图。请把图片里的岗位描述文字完整、原样地提取出来，"
    "保留原有的换行与条目结构。\n"
    "只输出提取到的文字，不要添加任何解释、总结、标题或 Markdown 标记。\n"
    "如果图片里没有可识别的文字，只输出一个空字符串。"
)


class ImageTextService:
    def __init__(self, *, llm: LLMProvider, model: str) -> None:
        self._llm = llm
        self._model = model

    async def extract(self, image: bytes, *, media_type: str) -> str:
        if not self._llm.supports_images:
            raise NotAvailableError(
                f"当前模型（{self._llm.name}）不支持图片识别，请直接粘贴 JD 文本。",
                details={"llm_provider": self._llm.name},
            )
        try:
            text = await self._llm.extract_text_from_image(
                image,
                media_type=media_type,
                instruction=_INSTRUCTION,
                model=self._model,
            )
        except LLMError as exc:
            raise UpstreamError(
                f"识别图片失败：{exc}",
                details={"retryable": exc.retryable},
            ) from exc
        return text.strip()
