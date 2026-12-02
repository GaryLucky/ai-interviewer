"""Extract resume text with local Unstructured partitioners.

Spec §F1 requires PDF, DOCX and TXT, and requires that when extraction yields
nothing the user is offered the paste route instead of being stuck. So this
never raises for "extracted zero characters" — it returns an empty string plus
a warning, and the API surfaces that as ``needs_manual_input``.

Encoding matters more than it looks: a Chinese resume saved as GBK decodes to
mojibake under UTF-8 without erroring (``errors="replace"`` would silently
corrupt it), so candidate encodings are tried in order and a total failure is
reported rather than guessed at.
"""

from __future__ import annotations

import io
import logging
import re
from pathlib import Path

from app.core.exceptions import InvalidRequestError
from app.modules.materials.domain.extraction import ExtractionResult

__all__ = ["ExtractionResult", "SUPPORTED_EXTENSIONS", "extract_text"]

logger = logging.getLogger(__name__)

SUPPORTED_EXTENSIONS: tuple[str, ...] = (".pdf", ".docx", ".txt", ".md")

#: Tried in order for text formats. utf-8-sig strips a BOM if present.
_TEXT_ENCODINGS: tuple[str, ...] = ("utf-8-sig", "utf-8", "gb18030", "utf-16")

_WHITESPACE_RUN = re.compile(r"[ \t　]+")
_BLANK_LINE_RUN = re.compile(r"\n{3,}")



def extract_text(data: bytes, filename: str) -> ExtractionResult:
    """Extract text from ``data`` based on the file's extension.

    Raises:
        InvalidRequestError: unsupported extension, empty file, or a damaged
            file the relevant parser refuses.
    """
    if not data:
        raise InvalidRequestError("上传的文件是空的。", details={"field": "file"})

    suffix = Path(filename).suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        raise InvalidRequestError(
            f"暂不支持 {suffix or '这种'} 格式。"
            f"支持的类型：{'、'.join(SUPPORTED_EXTENSIONS)}。"
            "你也可以直接粘贴简历文本。",
            details={"supported": list(SUPPORTED_EXTENSIONS)},
        )

    if suffix == ".pdf":
        raw, warnings = _extract_pdf(data)
    elif suffix == ".docx":
        raw, warnings = _extract_docx(data)
    else:
        raw, warnings = _extract_plain(data, suffix=suffix)

    text = _normalise(raw)
    if not text.strip():
        warnings.append(
            "没有从文件里提取到文字，可能是扫描件或图片型文档，请直接粘贴简历文本。"
        )
    return ExtractionResult(text=text, warnings=warnings)


def _extract_plain(data: bytes, *, suffix: str = ".txt") -> tuple[str, list[str]]:
    encodings = ("utf-16",) if data.startswith((b"\xff\xfe", b"\xfe\xff")) else _TEXT_ENCODINGS
    for encoding in encodings:
        try:
            text = data.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        return "", ["无法识别文件编码，请直接粘贴简历文本。"]
    if not text.strip():
        return "", []
    return _partition(text=text, suffix=suffix)


def _extract_pdf(data: bytes) -> tuple[str, list[str]]:
    # Unstructured/pdfminer can swallow malformed-PDF errors and return no
    # elements. Reject a clearly invalid upload before treating it as a scan.
    if b"%PDF-" not in data[:1024]:
        raise InvalidRequestError("无法解析这个 PDF，文件可能已损坏。请直接粘贴简历文本。")
    return _partition(data=data, suffix=".pdf")


def _extract_docx(data: bytes) -> tuple[str, list[str]]:
    return _partition(data=data, suffix=".docx")


def _partition(
    *, suffix: str, data: bytes = b"", text: str = ""
) -> tuple[str, list[str]]:
    """Local Unstructured partitioners; no API key or remote document upload.

    Explicit PDF fast mode reads the text layer without downloading layout
    models on the first upload. Scans return the existing manual-input warning.
    DOCX elements preserve the document's paragraph/table order.
    """
    try:
        if suffix == ".pdf":
            from unstructured.partition.pdf import partition_pdf

            elements = partition_pdf(
                file=io.BytesIO(data), strategy="fast", languages=["chi_sim", "eng"]
            )
        elif suffix == ".docx":
            from unstructured.partition.docx import partition_docx

            elements = partition_docx(file=io.BytesIO(data))
        elif suffix == ".md":
            from unstructured.partition.md import partition_md

            elements = partition_md(text=text)
        else:
            from unstructured.partition.text import partition_text

            # Keep resume line boundaries instead of joining short lines.
            elements = partition_text(text=text, paragraph_grouper=lambda value: value)
    except ImportError as exc:
        raise InvalidRequestError(
            "服务器缺少 Unstructured 解析依赖，请安装 backend/requirements.txt。"
        ) from exc
    except Exception as exc:
        logger.warning("Unstructured extraction failed: format=%s error=%s", suffix, type(exc).__name__)
        raise InvalidRequestError(
            "无法解析这个文件，可能已加密或损坏。请更换文件或直接粘贴简历文本。"
        ) from exc

    contents = [str(element).strip() for element in elements if str(element).strip()]
    pages = {
        getattr(element.metadata, "page_number", None)
        for element in elements
        if getattr(element, "metadata", None) is not None
    } - {None}
    warnings = []
    if suffix == ".pdf" and len(pages) > 1:
        warnings.append(f"已从 {len(pages)} 页 PDF 中提取文字，请确认内容完整。")
    return "\n\n".join(contents), warnings


def _normalise(text: str) -> str:
    """Tidy whitespace without destroying line structure."""
    # PDF font mappings can yield NUL characters even when extraction succeeds.
    # They carry no readable content and PostgreSQL rejects them in text fields.
    text = text.replace("\x00", "")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = _WHITESPACE_RUN.sub(" ", text)
    text = "\n".join(line.strip() for line in text.split("\n"))
    return _BLANK_LINE_RUN.sub("\n\n", text).strip()


class UnstructuredDocumentParser:
    def parse(self, data: bytes, filename: str) -> ExtractionResult:
        return extract_text(data, filename)
