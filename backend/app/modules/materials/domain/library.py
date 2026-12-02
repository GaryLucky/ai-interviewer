"""Reusable materials have their own lifetime, independent of interviews."""

from datetime import datetime, timezone
from typing import Literal, Protocol
from uuid import uuid4

from pydantic import BaseModel, Field

MaterialKind = Literal["resume", "jd"]


class SavedMaterial(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex)
    kind: MaterialKind
    title: str
    text: str
    source_filename: str = ""
    has_source_file: bool = False
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class MaterialLibrary(Protocol):
    def add(self, material: SavedMaterial, source_file: bytes | None = None) -> None: ...
    def get_source(self, material_id: str) -> bytes | None: ...
    def get(self, material_id: str) -> SavedMaterial | None: ...
    def list_recent(self, kind: MaterialKind, *, limit: int, offset: int) -> list[SavedMaterial]: ...
    def rename(self, material_id: str, title: str) -> bool: ...
    def delete(self, material_id: str) -> bool: ...
