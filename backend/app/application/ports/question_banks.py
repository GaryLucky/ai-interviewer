"""Snapshot boundary for future workflow nodes and interview creation."""
from typing import Protocol
from pydantic import BaseModel


class QuestionDocumentSnapshot(BaseModel):
    id: str
    filename: str
    text: str


class QuestionBankSnapshot(BaseModel):
    id: str
    title: str
    documents: list[QuestionDocumentSnapshot]


class QuestionBankReader(Protocol):
    def snapshot(self, bank_id: str) -> QuestionBankSnapshot: ...
