"""Persistent resume/JD library including original uploaded documents."""

from datetime import datetime
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile
from pydantic import BaseModel, Field, field_validator
from starlette.concurrency import run_in_threadpool

from app.core.config import Settings
from app.core.exceptions import InvalidRequestError
from app.interfaces.http.dependencies import get_settings_dep, get_material_service
from app.modules.materials.domain.library import MaterialKind, SavedMaterial
from app.modules.materials.application.library_service import MaterialService

router = APIRouter(prefix="/materials/library", tags=["material library"])


class MaterialInput(BaseModel):
    kind: MaterialKind
    title: str = Field(min_length=1, max_length=120)
    text: str = Field(min_length=1, max_length=200_000)
    source_filename: str = Field(default="", max_length=255)

    @field_validator("title", "text")
    @classmethod
    def not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("名称和内容不能为空。")
        return value.strip()


class RenameInput(BaseModel):
    title: str = Field(min_length=1, max_length=120)

    @field_validator("title")
    @classmethod
    def not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("名称不能为空。")
        return value.strip()


class MaterialSummary(BaseModel):
    id: str
    kind: MaterialKind
    title: str
    source_filename: str
    has_source_file: bool = False
    character_count: int
    preview: str
    created_at: datetime
    updated_at: datetime


class MaterialPage(BaseModel):
    items: list[MaterialSummary]
    has_more: bool
    next_offset: int | None


class UploadResult(BaseModel):
    material: SavedMaterial
    warnings: list[str]


@router.get("", response_model=MaterialPage)
def list_materials(
    kind: MaterialKind = Query(...),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    service: MaterialService = Depends(get_material_service),
) -> MaterialPage:
    rows = service.list_recent(kind, limit=limit + 1, offset=offset)
    return MaterialPage(
        items=[MaterialSummary(
            **row.model_dump(exclude={"text"}), character_count=len(row.text),
            preview=" ".join(row.text.split())[:100],
        ) for row in rows[:limit]],
        has_more=len(rows) > limit, next_offset=offset + limit if len(rows) > limit else None,
    )


@router.post("", response_model=SavedMaterial, status_code=201)
def save_material(payload: MaterialInput, service: MaterialService = Depends(get_material_service)) -> SavedMaterial:
    return service.save(**payload.model_dump())


@router.post("/upload", response_model=UploadResult, status_code=201)
async def upload_material(
    kind: MaterialKind = Form(...),
    title: str = Form(default="", max_length=120),
    file: UploadFile = File(...),
    settings: Settings = Depends(get_settings_dep),
    service: MaterialService = Depends(get_material_service),
) -> UploadResult:
    data = await file.read(settings.max_upload_bytes + 1)
    if len(data) > settings.max_upload_bytes:
        raise InvalidRequestError("文件超过上传大小上限。")
    material, warnings = await run_in_threadpool(
        service.upload, kind=kind, data=data, filename=file.filename or "材料", title=title
    )
    return UploadResult(material=material, warnings=warnings)


@router.get("/{material_id}", response_model=SavedMaterial)
def read_material(material_id: str, service: MaterialService = Depends(get_material_service)) -> SavedMaterial:
    return service.get(material_id)


@router.get("/{material_id}/source")
def read_material_source(material_id: str, service: MaterialService = Depends(get_material_service)) -> Response:
    material, data = service.get_source(material_id)
    suffix = Path(material.source_filename).suffix.lower()
    media_type = {
        ".pdf": "application/pdf", ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ".txt": "text/plain", ".md": "text/markdown",
    }.get(suffix, "application/octet-stream")
    disposition = "inline" if suffix == ".pdf" else "attachment"
    return Response(data, media_type=media_type, headers={
        "Content-Disposition": f"{disposition}; filename*=UTF-8''{quote(material.source_filename, safe='')}",
        "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
    })


@router.patch("/{material_id}", response_model=SavedMaterial)
def rename_material(material_id: str, payload: RenameInput, service: MaterialService = Depends(get_material_service)) -> SavedMaterial:
    return service.rename(material_id, payload.title)


@router.delete("/{material_id}", status_code=204)
def delete_material(material_id: str, service: MaterialService = Depends(get_material_service)) -> Response:
    service.delete(material_id)
    return Response(status_code=204)
