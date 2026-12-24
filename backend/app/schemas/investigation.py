"""Typed plan, tool request, evidence, and result models for investigation."""

from datetime import datetime, timezone
from enum import StrEnum
from uuid import UUID, uuid4
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.api import AnomalyCategory


class ReadOperation(StrEnum):
    LOGS_SEARCH = "logs.search"
    METRICS_READ = "metrics.read"
    TRACES_READ = "traces.read"
    DEPLOYMENTS_LIST = "deployments.list"


class ToolAttemptStatus(StrEnum):
    COMPLETED = "completed"
    UNCONFIGURED = "unconfigured"
    BLOCKED = "blocked"
    BUDGET_EXHAUSTED = "budget_exhausted"
    FAILED = "failed"


class HypothesisEvidenceStatus(StrEnum):
    NO_EVIDENCE = "no_evidence"
    EVIDENCE_GATHERED = "evidence_gathered"


class EvidenceQuery(BaseModel):
    """A constrained read request; no URL, method, SQL, or arbitrary tool name."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    id: UUID = Field(default_factory=uuid4)
    operation: ReadOperation
    service: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9._:/-]+$")
    start: datetime
    end: datetime
    category: AnomalyCategory
    search_terms: list[str] = Field(default_factory=list, max_length=8)
    hypothesis_ids: list[UUID] = Field(min_length=1, max_length=8)
    limit: int = Field(default=50, ge=1, le=100)

    @field_validator("start", "end")
    @classmethod
    def normalize_datetime(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("query timestamps must include a timezone")
        return value.astimezone(timezone.utc)

    @field_validator("search_terms")
    @classmethod
    def validate_search_terms(cls, value: list[str]) -> list[str]:
        normalized = []
        for term in value:
            term = term.strip()
            if not term or len(term) > 100 or any(ord(character) < 32 for character in term):
                raise ValueError("search terms must be non-empty printable strings of at most 100 characters")
            normalized.append(term)
        return list(dict.fromkeys(normalized))

    @model_validator(mode="after")
    def validate_window(self) -> "EvidenceQuery":
        if self.end <= self.start:
            raise ValueError("query end must be later than query start")
        return self


class Hypothesis(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    id: UUID = Field(default_factory=uuid4)
    title: str = Field(min_length=3, max_length=120)
    statement: str = Field(min_length=8, max_length=1000)
    service: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9._:/-]+$")
    expected_operations: list[ReadOperation] = Field(min_length=1, max_length=4)


class InvestigationPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    hypotheses: list[Hypothesis] = Field(min_length=1, max_length=8)
    requests: list[EvidenceQuery] = Field(max_length=20)

    @model_validator(mode="after")
    def validate_references(self) -> "InvestigationPlan":
        hypothesis_ids = {hypothesis.id for hypothesis in self.hypotheses}
        if len(hypothesis_ids) != len(self.hypotheses):
            raise ValueError("hypothesis IDs must be unique")
        for request in self.requests:
            if not set(request.hypothesis_ids).issubset(hypothesis_ids):
                raise ValueError("evidence request references an unknown hypothesis")
        return self


class EvidenceArtifact(BaseModel):
    """Evidence returned by a configured read-only connector."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    source_type: str = Field(min_length=1, max_length=64)
    source_ref: str = Field(min_length=1, max_length=1000)
    service: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9._:/-]+$")
    observed_at: datetime
    summary: str = Field(min_length=1, max_length=2000)

    @field_validator("observed_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("evidence timestamp must include a timezone")
        return value.astimezone(timezone.utc)


class InvestigationEvidence(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID = Field(default_factory=uuid4)
    query_id: UUID
    operation: ReadOperation
    source_type: str
    source_ref: str
    service: str
    observed_at: datetime
    seconds_from_alert: int
    summary: str
    hypothesis_ids: list[UUID]


class ToolAttempt(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query_id: UUID
    operation: ReadOperation
    service: str
    status: ToolAttemptStatus
    counted: bool
    result_count: int = Field(default=0, ge=0)
    error_code: str | None = None


class HypothesisCoverage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    hypothesis_id: UUID
    evidence_ids: list[UUID] = Field(default_factory=list)
    status: HypothesisEvidenceStatus


class InvestigationResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    alert_id: UUID
    hypotheses: list[Hypothesis]
    evidence: list[InvestigationEvidence]
    attempts: list[ToolAttempt]
    hypothesis_coverage: list[HypothesisCoverage]
    tool_call_count: int = Field(ge=0, le=10)
    tool_call_limit: int = Field(ge=1, le=10)
    budget_exhausted: bool
    planner_mode: Literal["rules", "model"]


class InvestigationRequestContext(BaseModel):
    """Small agent input assembled from a triage context."""

    model_config = ConfigDict(extra="forbid")

    alert_id: UUID
    affected_service: str
    anomaly_category: AnomalyCategory
    investigation_window_start: datetime
    investigation_window_end: datetime
    related_services: list[str] = Field(default_factory=list, max_length=100)
