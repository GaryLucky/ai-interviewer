"""Grounding, coverage, persistence and degraded-mode behavior."""

import copy

import pytest

from app.application.ports.llm import GenerationResult, LLMError
from app.application.ports.schema_names import MATERIAL_MATCH_SCHEMA_NAME
from app.core.config import Settings
from app.modules.interviews.application.interview_service import InterviewService
from app.modules.interviews.application.material_matching import MaterialMatchingStep
from app.modules.interviews.application.prompts import build_question_request, build_report_request
from app.modules.interviews.application.question_fallback import build_fallback_question
from app.modules.interviews.domain.entities.interview import EndMode, InterviewSession, Question
from app.modules.interviews.domain.entities.material_match import MaterialMatch, RequirementMatch
from app.modules.interviews.domain.services.matching_policy import select_question_target
from app.modules.interviews.infrastructure.repositories.sqlite import SQLiteInterviewRepository
from app.modules.interviews.interfaces.http.schemas import build_session_view

JD = "核心要求：熟悉 Python；掌握 SQL"
RESUME = "负责 Python 订单接口开发。使用 SQL 优化查询。"


def _row(**changes):
    row = dict(
        competency="Python 后端", jd_requirement="熟悉 Python", priority="high",
        resume_evidence=["负责 Python 订单接口开发"], evidence_status="evidence_found",
        verification_points=["核实个人负责的接口和性能结果"],
    )
    row.update(changes)
    return row


class Provider:
    name = "fake"

    def __init__(self, rows=None, error=None):
        self.rows = rows if rows is not None else [_row()]
        self.error = error
        self.requests = []

    async def generate_structured(self, request):
        self.requests.append(request)
        if request.schema_name == MATERIAL_MATCH_SCHEMA_NAME:
            if self.error:
                raise self.error
            return GenerationResult(data={"requirements": copy.deepcopy(self.rows)}, model="test-model")
        return GenerationResult(data={
            "question": "请说明你的做法。", "is_followup": False,
            "focus_jd_point": "模型自由改写的要求", "focus_resume_point": "并不存在的经历",
            "rationale": "核实经验",
        }, model="test-model")


@pytest.mark.asyncio
async def test_matching_filters_fabricated_quotes_and_downgrades_evidence():
    provider = Provider([
        _row(resume_evidence=["负责 Python 订单接口开发", "主导百万并发系统"]),
        _row(jd_requirement="必须精通 Kubernetes"),
        _row(competency="SQL", jd_requirement="掌握 SQL", resume_evidence=["不存在的简历原文"]),
    ])
    result = await MaterialMatchingStep(provider, model="m").analyze(jd_text=JD, resume_text=RESUME)
    assert result.status == "ready"
    assert len(result.requirements) == 2
    assert result.requirements[0].resume_evidence == ["负责 Python 订单接口开发"]
    assert result.requirements[0].evidence_status == "partial_evidence"
    assert result.requirements[1].resume_evidence == []
    assert result.requirements[1].evidence_status == "no_evidence"
    assert result.warnings


@pytest.mark.asyncio
@pytest.mark.parametrize("error", [LLMError("overloaded"), TimeoutError()])
async def test_matching_failure_keeps_pending_requirements_without_false_evidence(error):
    result = await MaterialMatchingStep(Provider(error=error), model="m").analyze(jd_text=JD, resume_text=RESUME)
    assert result.status == "unavailable"
    assert result.requirements
    assert all(item.evidence_status == "no_evidence" and not item.resume_evidence for item in result.requirements)


@pytest.mark.asyncio
async def test_offline_analysis_never_calls_provider():
    provider = Provider()
    result = await MaterialMatchingStep(provider, model="echo", offline=True).analyze(jd_text=JD, resume_text=RESUME)
    assert result.status == "offline"
    assert not provider.requests


def _session():
    return InterviewSession(
        jd_text=JD, resume_text=RESUME, mode=EndMode.BY_QUESTION_COUNT, question_limit=5,
        material_match=MaterialMatch(status="ready", requirements=[
            RequirementMatch(id="req-1", **_row()),
            RequirementMatch(id="req-2", **_row(competency="SQL", jd_requirement="掌握 SQL", resume_evidence=[], evidence_status="no_evidence", priority="medium")),
        ]),
    )


def test_coverage_moves_to_unasked_requirement_and_followup_does_not_advance_it():
    session = _session()
    assert select_question_target(session).id == "req-1"
    session.questions.append(Question(index=1, text="Python?", requirement_id="req-1"))
    assert select_question_target(session).id == "req-2"
    session.questions.append(Question(index=2, text="细节?", requirement_id="req-1", is_followup=True))
    assert select_question_target(session).id == "req-2"
    request = build_question_request(session, model="m")
    assert "requirement_id=req-2" in request.task
    assert "简历证据" in request.task
    assert "提问覆盖记录" in build_report_request(session, model="m").task


def test_fallback_targets_gap_without_pairing_unrelated_resume_and_varies_angles():
    session = _session()
    session.questions.append(Question(index=1, text="Python?", requirement_id="req-1"))
    first = build_fallback_question(session, allow_followup=False)
    assert first["focus_jd_point"] == "掌握 SQL"
    assert first["focus_resume_point"] == ""
    session.questions.append(Question(index=2, text=first["question"], requirement_id="req-2"))
    # Limit to one requirement to verify angle rotation after full coverage.
    session.material_match.requirements = [session.material_match.requirements[1]]
    second = build_fallback_question(session, allow_followup=False)
    assert second["question"] != first["question"]


@pytest.mark.asyncio
async def test_match_runs_once_and_survives_reload_and_drives_question_focus(tmp_path):
    settings = Settings(_env_file=None, llm_provider="deepseek", llm_api_key="test")
    provider = Provider([_row(), _row(competency="SQL", jd_requirement="掌握 SQL", resume_evidence=[], evidence_status="no_evidence")])
    repo = SQLiteInterviewRepository(database_path=tmp_path / "test.db", ttl_seconds=60)
    try:
        service = InterviewService(repository=repo, llm=provider, settings=settings)
        session = await service.create_session(jd_text=JD, resume_text=RESUME, mode=EndMode.BY_QUESTION_COUNT, question_limit=3)
        assert session.material_match.status == "ready"
        assert session.current_question.requirement_id == "req-1"
        assert session.current_question.focus_resume_point == "负责 Python 订单接口开发"
        service.start(session.id)
        await service.submit_answer(session.id, question_id=session.current_question.id, answer_text="我负责接口设计和实现，使用压测验证性能，优化后延迟降低了一半。")
        loaded = repo.get(session.id)
        assert loaded.material_match == session.material_match
        assert loaded.current_question.requirement_id == "req-2"
        assert loaded.current_question.focus_resume_point == ""
        assert sum(r.schema_name == MATERIAL_MATCH_SCHEMA_NAME for r in provider.requests) == 1
        assert build_session_view(loaded, settings=settings).material_match is not None
    finally:
        repo.close()


def test_old_persisted_sessions_remain_readable_without_matching_field():
    session = InterviewSession.model_validate({"jd_text": JD, "resume_text": RESUME, "mode": "by_question_count"})
    assert session.material_match is None
