"""Question collections and documents, independent of interview sessions."""
from datetime import datetime, timezone
from typing import Protocol
from uuid import uuid4
from pydantic import BaseModel, Field


class BankDocument(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex)
    bank_id: str
    filename: str
    text: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class QuestionBank(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex)
    title: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    documents: list[BankDocument] = Field(default_factory=list)


class QuestionBankSummary(BaseModel):
    id: str
    title: str
    created_at: datetime
    document_count: int
    character_count: int


class BankRepository(Protocol):
    def create(self, bank: QuestionBank) -> None: ...
    def list(self) -> list[QuestionBankSummary]: ...
    def get(self, bank_id: str) -> QuestionBank | None: ...
    def add_document(self, document: BankDocument, source: bytes) -> None: ...
    def rename(self, bank_id: str, title: str) -> bool: ...
    def delete(self, bank_id: str) -> bool: ...
    def delete_document(self, bank_id: str, document_id: str) -> bool: ...
