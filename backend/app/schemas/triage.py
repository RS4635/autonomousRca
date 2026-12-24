"""Typed inputs and outputs for the triage agent."""

from datetime import datetime, timezone
from enum import StrEnum
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.api import AnomalyCategory, Severity


class DependencyDirection(StrEnum):
    UPSTREAM = "upstream"
    DOWNSTREAM = "downstream"
    UNKNOWN = "unknown"


class DependencyStatus(StrEnum):
    AVAILABLE = "available"
    UNCONFIGURED = "unconfigured"


class ServiceDependency(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    service: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9._:/-]+$")
    direction: DependencyDirection = DependencyDirection.UNKNOWN


class DependencyLookup(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: DependencyStatus
    source: str | None = None
    dependencies: list[ServiceDependency] = Field(default_factory=list, max_length=100)


class TriageAssessment(BaseModel):
    """LLM output schema; every field is validated before use."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    category: AnomalyCategory
    lookback_seconds: int = Field(ge=300, le=86_400)
    summary: str = Field(min_length=1, max_length=1200)
    relevant_dependencies: list[str] = Field(default_factory=list, max_length=100)


class TriageContext(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    alert_id: UUID
    affected_service: str
    anomaly_category: AnomalyCategory
    severity: Severity
    investigation_window_start: datetime
    investigation_window_end: datetime
    related_dependencies: list[ServiceDependency] = Field(default_factory=list)
    dependency_status: DependencyStatus
    dependency_source: str | None = None
    summary: str = Field(min_length=1, max_length=1200)
    lookback_seconds: int = Field(ge=300, le=86_400)
    agent_mode: Literal["rules", "model"]

    @field_validator("investigation_window_start", "investigation_window_end")
    @classmethod
    def normalize_window_time(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("investigation window timestamps must include a timezone")
        return value.astimezone(timezone.utc)

    @model_validator(mode="after")
    def validate_window(self) -> "TriageContext":
        if self.investigation_window_end <= self.investigation_window_start:
            raise ValueError("investigation window end must follow its start")
        return self
