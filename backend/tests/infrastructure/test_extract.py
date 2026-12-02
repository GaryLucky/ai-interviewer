"""Resume extraction tests — spec §F1."""

from __future__ import annotations

import io

import pytest

from app.core.exceptions import InvalidRequestError
from app.infrastructure.utils.extract import extract_text

RESUME_ZH = "张三\n5 年后端开发经验\n熟悉 Python 与 FastAPI"


def test_extracts_utf8_text() -> None:
    result = extract_text(RESUME_ZH.encode("utf-8"), "resume.txt")
    assert "张三" in result.text
    assert result.warnings == []
    assert result.is_empty is False


def test_extracts_gbk_text() -> None:
    """A Chinese resume saved as GBK must not come back as mojibake."""
    result = extract_text(RESUME_ZH.encode("gb18030"), "resume.txt")
    assert "张三" in result.text


def test_strips_a_utf8_bom() -> None:
    result = extract_text(b"\xef\xbb\xbf" + RESUME_ZH.encode("utf-8"), "resume.txt")
    assert not result.text.startswith("﻿")
    assert "张三" in result.text


def test_markdown_is_accepted() -> None:
    result = extract_text(b"# Resume\n\n- Python", "resume.md")
    assert "Resume" in result.text


def test_whitespace_is_normalised_without_losing_lines() -> None:
    result = extract_text("a\n\n\n\n\nb".encode(), "resume.txt")
    assert result.text == "a\n\nb"


def test_pdf_nul_characters_are_removed_before_persistence(monkeypatch) -> None:
    from unstructured.documents.elements import Text
    from unstructured.partition import pdf

    monkeypatch.setattr(pdf, "partition_pdf", lambda **kwargs: [
        Text("张\x00三\nPython\x00 后端开发"),
    ])
    result = extract_text(_pdf_bytes(with_text=True), "resume.pdf")
    assert result.text == "张三\nPython 后端开发"
    assert "\x00" not in result.text


def test_nul_only_text_is_empty_after_normalisation() -> None:
    result = extract_text(b"\x00\x00", "resume.txt")
    assert result.is_empty


@pytest.mark.parametrize("filename", ["resume.docx.bak", "photo.png", "resume"])
def test_unsupported_extensions_are_rejected_with_guidance(filename: str) -> None:
    with pytest.raises(InvalidRequestError) as excinfo:
        extract_text(b"data", filename)
    assert "粘贴" in excinfo.value.message


def test_empty_upload_is_rejected() -> None:
    with pytest.raises(InvalidRequestError):
        extract_text(b"", "resume.txt")


def test_blank_content_reports_manual_input_instead_of_failing() -> None:
    """A scanned PDF must route the user to paste, not to an error page."""
    result = extract_text("   \n  \n".encode(), "resume.txt")
    assert result.is_empty is True
    assert any("粘贴" in warning for warning in result.warnings)


def test_corrupt_pdf_reports_manual_input() -> None:
    with pytest.raises(InvalidRequestError) as excinfo:
        extract_text(b"definitely not a pdf", "resume.pdf")
    assert "粘贴" in excinfo.value.message


def test_extracts_utf16_text_without_mojibake() -> None:
    result = extract_text(RESUME_ZH.encode("utf-16"), "resume.txt")
    assert "张三" in result.text


def test_docx_keeps_table_between_surrounding_paragraphs() -> None:
    from docx import Document

    document = Document()
    document.add_paragraph("Before project experience")
    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Python developer"
    table.cell(0, 1).text = "Order service"
    document.add_paragraph("After project experience")
    buffer = io.BytesIO()
    document.save(buffer)
    result = extract_text(buffer.getvalue(), "resume.docx")
    assert result.text.index("Before") < result.text.index("Order service") < result.text.index("After")


def _pdf_bytes(*, with_text: bool) -> bytes:
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    writer = PdfWriter()
    page = writer.add_blank_page(width=612, height=792)
    if with_text:
        font = DictionaryObject({
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        })
        page[NameObject("/Resources")] = DictionaryObject({
            NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)})
        })
        stream = DecodedStreamObject()
        stream.set_data(b"BT /F1 12 Tf 72 720 Td (Python backend developer) Tj ET")
        page[NameObject("/Contents")] = writer._add_object(stream)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def test_pdf_extracts_real_text_layer() -> None:
    result = extract_text(_pdf_bytes(with_text=True), "resume.pdf")
    assert "Python backend developer" in result.text


def test_pdf_without_text_offers_manual_input() -> None:
    result = extract_text(_pdf_bytes(with_text=False), "scanned.pdf")
    assert result.is_empty
    assert any("扫描件" in warning for warning in result.warnings)
