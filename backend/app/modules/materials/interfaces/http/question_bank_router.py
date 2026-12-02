from fastapi import APIRouter, Depends, Request, UploadFile, File, Response
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool
from app.core.exceptions import InvalidRequestError
from app.modules.materials.application.question_banks import QuestionBankService
from app.interfaces.http.dependencies import get_question_bank_service

router = APIRouter(prefix="/question-banks", tags=["question banks"])


class BankInput(BaseModel):
    title: str = Field(min_length=1, max_length=120)


def summary(bank):
    if hasattr(bank, "document_count"):
        return bank.model_dump()
    return {"id": bank.id, "title": bank.title, "created_at": bank.created_at,
        "document_count": len(bank.documents), "character_count": sum(len(d.text) for d in bank.documents)}


@router.get("")
def list_banks(service=Depends(get_question_bank_service)):
    return {"items": [summary(bank) for bank in service.list()]}


@router.post("", status_code=201)
def create_bank(payload: BankInput, service=Depends(get_question_bank_service)):
    return summary(service.create(payload.title))


@router.get("/{bank_id}")
def get_bank(bank_id: str, service=Depends(get_question_bank_service)):
    bank = service.get(bank_id)
    return {**summary(bank), "documents": [
        {"id": d.id, "filename": d.filename, "character_count": len(d.text), "created_at": d.created_at} for d in bank.documents
    ]}


@router.patch("/{bank_id}")
def rename_bank(bank_id: str, payload: BankInput, service=Depends(get_question_bank_service)):
    return summary(service.rename(bank_id, payload.title))


@router.delete("/{bank_id}", status_code=204)
def delete_bank(bank_id: str, service=Depends(get_question_bank_service)):
    service.delete(bank_id)
    return Response(status_code=204)


@router.post("/{bank_id}/documents", status_code=201)
async def upload_document(bank_id: str, request: Request, file: UploadFile = File(...), service=Depends(get_question_bank_service)):
    limit = request.app.state.settings.max_upload_bytes
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise InvalidRequestError("文档超过上传大小上限。")
    document, warnings = await run_in_threadpool(service.upload, bank_id, data, file.filename or "document")
    return {"id": document.id, "filename": document.filename, "character_count": len(document.text), "warnings": warnings}


@router.delete("/{bank_id}/documents/{document_id}", status_code=204)
def delete_document(bank_id: str, document_id: str, service=Depends(get_question_bank_service)):
    service.delete_document(bank_id, document_id)
    return Response(status_code=204)
