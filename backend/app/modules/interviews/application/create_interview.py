"""Coordinate material snapshots and interview creation outside HTTP."""

from app.application.ports.materials import MaterialReader
from app.core.exceptions import InvalidRequestError
from app.modules.interviews.application.interview_service import InterviewService
from app.modules.interviews.domain.entities.interview import EndMode, InterviewSession, InterviewFormat
from app.application.ports.question_banks import QuestionBankReader


class CreateInterview:
    def __init__(self, interviews: InterviewService, materials: MaterialReader, question_banks: QuestionBankReader | None = None) -> None:
        self._interviews = interviews
        self._materials = materials
        self._question_banks = question_banks

    async def execute(
        self, *, mode: EndMode, jd_text: str = "", resume_text: str = "",
        jd_material_id: str | None = None, resume_material_id: str | None = None,
        duration_minutes: int | None = None, question_limit: int | None = None,
        interview_format: InterviewFormat = InterviewFormat.PROJECT, question_bank_id: str | None = None,
    ) -> InterviewSession:
        for text, material_id in ((jd_text, jd_material_id), (resume_text, resume_material_id)):
            if bool(text.strip()) == bool(material_id):
                raise InvalidRequestError("请为每项材料选择库记录或填写临时文本，不能同时提供。")
        jd = self._materials.resolve(jd_material_id, kind="jd") if jd_material_id else None
        resume = self._materials.resolve(resume_material_id, kind="resume") if resume_material_id else None
        if interview_format == InterviewFormat.PROJECT and question_bank_id:
            raise InvalidRequestError("项目面无需选择八股集。")
        bank = None
        if question_bank_id:
            if self._question_banks is None:
                raise InvalidRequestError("八股集服务尚未配置。")
            bank = self._question_banks.snapshot(question_bank_id)
        return await self._interviews.create_session(
            jd_text=jd.text if jd else jd_text, resume_text=resume.text if resume else resume_text,
            mode=mode, duration_minutes=duration_minutes, question_limit=question_limit,
            jd_material_id=jd.id if jd else None, resume_material_id=resume.id if resume else None,
            jd_material_title=jd.title if jd else "", resume_material_title=resume.title if resume else "",
            interview_format=interview_format, question_bank=bank,
        )
