"""Interview report domain model.

The five sections required by spec §F4:

1. 岗位匹配点  -> ``job_match_points``
2. 回答亮点    -> ``answer_highlights``
3. 待改进点    -> ``improvements``
4. 行动建议    -> ``action_items``
5. 问答回顾    -> ``qa_review``

Only sections 1–4 are model-generated. ``qa_review`` is assembled by the
backend from the stored session so it reproduces the user's *confirmed*
answer text verbatim — a model asked to summarise a Q&A log will paraphrase
it, which would silently break the spec's "列出…用户确认后的回答文字".

The spec forbids 录用概率 and unfounded precise scores, so neither exists as
a field here — there is nowhere to put one.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field

__all__ = [
    "AnswerHighlight",
    "Improvement",
    "InterviewReport",
    "JobMatchPoint",
    "MatchSource",
    "QAReviewItem",
]


class MatchSource(StrEnum):
    """Where a claimed match is evidenced from."""

    RESUME = "resume"
    ANSWER = "answer"
    #: No evidence found. The spec requires saying so rather than inventing.
    INSUFFICIENT = "insufficient"


class JobMatchPoint(BaseModel):
    jd_requirement: str
    evidence: str
    source: MatchSource

    @property
    def is_supported(self) -> bool:
        return self.source != MatchSource.INSUFFICIENT


class AnswerHighlight(BaseModel):
    """A specific strength, tied to a specific question and answer."""

    question: str
    highlight: str


class Improvement(BaseModel):
    issue: str
    suggestion: str


class QAReviewItem(BaseModel):
    """One row of the verbatim Q&A review.

    ``answer`` is copied from ``Question.answer_text`` after the user confirms
    it, so edits the user made to the transcript are what appears here.
    """

    index: int
    question: str
    answer: str
    is_followup: bool = False


class InterviewReport(BaseModel):
    job_match_points: list[JobMatchPoint] = Field(default_factory=list)
    answer_highlights: list[AnswerHighlight] = Field(default_factory=list)
    improvements: list[Improvement] = Field(default_factory=list)
    action_items: list[str] = Field(default_factory=list)
    qa_review: list[QAReviewItem] = Field(default_factory=list)

    #: True when there was too little material to judge. The client surfaces
    #: ``insufficient_reason`` instead of showing empty sections.
    insufficient_material: bool = False
    insufficient_reason: str = ""

    generated_at: datetime
    #: Which model produced the analysis, for debugging. "echo" offline.
    model: str
    #: True when served from the session's stored report rather than
    #: regenerated — report generation is idempotent.
    cached: bool = False
