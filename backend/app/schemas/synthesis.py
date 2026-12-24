"""Structured evidence judgments and RCA diagnosis report models."""

from enum import StrEnum
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class EvidenceStance(StrEnum):
    SUPPORTS = "supports"
    CONTRADICTS = "contradicts"
    NEUTRAL = "neutral"


class EvidenceStrength(StrEnum):
    WEAK = "weak"
    MODERATE = "moderate"
    STRONG = "strong"


class DiagnosisOutcome(StrEnum):
    DIAGNOSED = "DIAGNOSED"
    INCONCLUSIVE = "INCONCLUSIVE"


class HypothesisStatus(StrEnum):
    LEADING = "leading"
    CONTRADICTED = "contradicted"
    UNRESOLVED = "unresolved"


class SynthesisMode(StrEnum):
    MODEL = "model"
    NO_EVIDENCE = "no_evidence"
    EVALUATOR_UNCONFIGURED = "evaluator_unconfigured"
    MODEL_ERROR = "model_error"
    INVALID_ASSESSMENT = "invalid_assessment"
    AMBIGUOUS = "ambiguous"


class EvidenceJudgment(BaseModel):
    """A model's evidence classification; it cannot invent evidence IDs."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    evidence_id: UUID
    hypothesis_id: UUID
    stance: EvidenceStance
    strength: EvidenceStrength
    rationale: str = Field(min_length=1, max_length=800)


class SynthesisAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    judgments: list[EvidenceJudgment] = Field(max_length=800)

    @model_validator(mode="after")
    def require_unique_pairs(self) -> "SynthesisAssessment":
        pairs = [(item.evidence_id, item.hypothesis_id) for item in self.judgments]
        if len(pairs) != len(set(pairs)):
            raise ValueError("each evidence/hypothesis pair must be judged only once")
        return self


class HypothesisScore(BaseModel):
    model_config = ConfigDict(extra="forbid")

    hypothesis_id: UUID
    title: str
    statement: str
    status: HypothesisStatus
    confidence: float = Field(ge=0, le=1)
    support_points: float = Field(ge=0)
    contradiction_points: float = Field(ge=0)
    supporting_evidence_ids: list[UUID] = Field(default_factory=list)
    contradicting_evidence_ids: list[UUID] = Field(default_factory=list)
    source_types: list[str] = Field(default_factory=list)


class SynthesisReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    investigation_id: UUID | None = None
    alert_id: UUID
    outcome: DiagnosisOutcome
    root_cause_hypothesis_id: UUID | None = None
    candidate_hypothesis_id: UUID | None = None
    root_cause_summary: str
    confidence: float = Field(ge=0, le=1)
    confidence_threshold: float = Field(ge=0, le=1)
    hypothesis_scores: list[HypothesisScore]
    evidence_judgments: list[EvidenceJudgment]
    evidence_ids: list[UUID]
    limitations: list[str] = Field(default_factory=list)
    mode: SynthesisMode
    scoring_method: Literal["weighted_evidence_v1"] = "weighted_evidence_v1"
