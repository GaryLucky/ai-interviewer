"""Serializable, source-grounded material analysis, stored with the session."""

from typing import Literal

from pydantic import BaseModel, Field


class RequirementMatch(BaseModel):
    id: str
    competency: str
    jd_requirement: str
    priority: Literal["high", "medium", "low"] = "medium"
    resume_evidence: list[str] = Field(default_factory=list)
    evidence_status: Literal["evidence_found", "partial_evidence", "no_evidence"] = "no_evidence"
    verification_points: list[str] = Field(default_factory=list)


class MaterialMatch(BaseModel):
    # Evidence found in a resume is a claim to verify, not a verified ability.
    status: Literal["ready", "unavailable", "offline"]
    requirements: list[RequirementMatch] = Field(default_factory=list)
    model: str = ""
    warnings: list[str] = Field(default_factory=list)
