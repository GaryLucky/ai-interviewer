from dataclasses import dataclass, field
from typing import Protocol


@dataclass
class ExtractionResult:
    text: str
    warnings: list[str] = field(default_factory=list)

    @property
    def is_empty(self) -> bool:
        return not self.text.strip()


class DocumentParser(Protocol):
    def parse(self, data: bytes, filename: str) -> ExtractionResult: ...
