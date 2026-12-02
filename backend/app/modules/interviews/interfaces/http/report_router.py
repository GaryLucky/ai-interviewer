"""HTTP surface for end-of-interview feedback."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response, status

from app.modules.interviews.interfaces.http.dependencies import get_report_service
from app.modules.interviews.domain.entities.report import InterviewReport
from app.modules.interviews.application.report_service import ReportService

__all__ = ["router"]

router = APIRouter(prefix="/interviews", tags=["reports"])


@router.post("/{session_id}/report", response_model=InterviewReport)
async def generate_report(
    session_id: str,
    service: ReportService = Depends(get_report_service),
) -> InterviewReport:
    """Return the interview's feedback report.

    Idempotent: repeated calls return the same stored report rather than
    regenerating it, so a client retry cannot produce a second, different
    report for the same interview.
    """
    return await service.get_or_generate(session_id)


@router.delete("/{session_id}/report", status_code=status.HTTP_204_NO_CONTENT)
async def delete_report(
    session_id: str,
    service: ReportService = Depends(get_report_service),
) -> Response:
    """Permanently remove a finished interview and its report."""

    service.delete_report(session_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
