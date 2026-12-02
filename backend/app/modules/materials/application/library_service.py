"""Material rules reusable from HTTP, jobs or a workflow node."""

from pathlib import Path

from app.application.ports.materials import MaterialSnapshot
from app.core.exceptions import InvalidRequestError, NotFoundError
from app.modules.materials.domain.extraction import DocumentParser
from app.modules.materials.domain.library import MaterialKind, MaterialLibrary, SavedMaterial


class MaterialService:
    def __init__(self, library: MaterialLibrary, parser: DocumentParser) -> None:
        self._library = library
        self._parser = parser

    def get(self, material_id: str) -> SavedMaterial:
        material = self._library.get(material_id)
        if material is None:
            raise NotFoundError("所选材料不存在或已删除，请重新选择。")
        return material

    def resolve(self, material_id: str, *, kind: MaterialKind) -> MaterialSnapshot:
        material = self.get(material_id)
        if material.kind != kind:
            raise InvalidRequestError("所选材料类型不正确，请分别选择岗位 JD 和简历。")
        return MaterialSnapshot(material.id, material.kind, material.title, material.text)

    def list_recent(self, kind: MaterialKind, *, limit: int, offset: int) -> list[SavedMaterial]:
        return self._library.list_recent(kind, limit=limit, offset=offset)

    def save(self, *, kind: MaterialKind, title: str, text: str, source_filename: str = "", source_file: bytes | None = None) -> SavedMaterial:
        title, text = title.strip(), text.strip()
        if not title or len(title) > 120:
            raise InvalidRequestError("材料名称应为1至120个字符。")
        if not text or len(text) > 200_000:
            raise InvalidRequestError("材料内容应为1至20万个字符。")
        material = SavedMaterial(kind=kind, title=title, text=text, source_filename=source_filename, has_source_file=source_file is not None)
        self._library.add(material, source_file=source_file)
        return material

    def upload(self, *, kind: MaterialKind, data: bytes, filename: str, title: str = "") -> tuple[SavedMaterial, list[str]]:
        filename = Path(filename.replace("\\", "/")).name[:255] or "材料"
        result = self._parser.parse(data, filename)
        if result.is_empty:
            raise InvalidRequestError("没有提取到文字，未保存材料。请使用含文字的文件或粘贴内容。", details={"warnings": result.warnings})
        material = self.save(kind=kind, title=title.strip() or Path(filename).stem[:120] or "未命名材料", text=result.text, source_filename=filename, source_file=data)
        return material, result.warnings

    def get_source(self, material_id: str) -> tuple[SavedMaterial, bytes]:
        material = self.get(material_id)
        data = self._library.get_source(material_id)
        if data is None:
            raise NotFoundError("这份材料没有保存原文件，可查看识别文字，或重新上传以预览原文件。")
        return material, data

    def rename(self, material_id: str, title: str) -> SavedMaterial:
        title = title.strip()
        if not title or len(title) > 120:
            raise InvalidRequestError("材料名称应为1至120个字符。")
        if not self._library.rename(material_id, title):
            raise NotFoundError("材料不存在或已删除。")
        return self.get(material_id)

    def delete(self, material_id: str) -> None:
        if not self._library.delete(material_id):
            raise NotFoundError("材料不存在或已删除。")
