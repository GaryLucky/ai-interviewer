"""Select coverage targets without another model call."""

from app.modules.interviews.domain.entities.interview import InterviewSession
from app.modules.interviews.domain.entities.material_match import RequirementMatch


def select_question_target(session: InterviewSession) -> RequirementMatch | None:
    if not session.material_match or not session.material_match.requirements:
        return None
    coverage = {item.id: 0 for item in session.material_match.requirements}
    for question in session.questions:
        if not question.is_followup and question.requirement_id in coverage:
            coverage[question.requirement_id] += 1
    priorities = {"high": 0, "medium": 1, "low": 2}
    return min(session.material_match.requirements, key=lambda item: (
        coverage[item.id], priorities[item.priority], not bool(item.resume_evidence),
    ))


def question_target(session: InterviewSession, *, is_followup: bool) -> RequirementMatch | None:
    if is_followup and session.questions and session.material_match:
        previous_id = session.questions[-1].requirement_id
        for item in session.material_match.requirements:
            if item.id == previous_id:
                return item
    return select_question_target(session)
