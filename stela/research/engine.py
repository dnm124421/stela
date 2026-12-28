"""Creator production lifecycle and structured video concept schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field

PRODUCTION_STAGES = [
    "IDEA",
    "RESEARCH",
    "SCRIPT",
    "RECORDING",
    "EDITING",
    "THUMBNAIL",
    "SEO",
    "APPROVAL",
    "SCHEDULED",
    "PUBLISHED",
    "ANALYSIS",
]


class VideoProject(BaseModel):
    project_id: str
    title: str
    stage: str = "IDEA"
    publish_target_date: str | None = None
    sponsor_name: str | None = None
    sponsor_approval_status: str = "not_applicable"
    thumbnail_ready: bool = False
    estimated_hours_remaining: float = 0.0
    notes: str = ""


class VideoConceptProposal(BaseModel):
    topic: str
    angle: str
    viewer_payoff: str
    supporting_evidence: list[str] = Field(default_factory=list)
    production_requirements: list[str] = Field(default_factory=list)
    estimated_effort_hours: float
    sponsor_fit: str = "general_tech"
    risks: list[str] = Field(default_factory=list)
    next_action: str
