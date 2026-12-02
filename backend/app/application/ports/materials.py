"""Public material-reading contract for application workflows."""

from dataclasses import dataclass
from typing import Protocol

from app.modules.materials.domain.library import MaterialKind


@dataclass(frozen=True)
class MaterialSnapshot:
    id: str
    kind: MaterialKind
    title: str
    text: str


class MaterialReader(Protocol):
    def resolve(self, material_id: str, *, kind: MaterialKind) -> MaterialSnapshot: ...
