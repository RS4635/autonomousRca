"""Validated API request and response models."""

import json
from datetime import datetime, timezone
from enum import StrEnum
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, from_attributes=True)


class Severity(StrEnum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class AnomalyCategory(StrEnum):
    ERROR_RATE = "error_rate"
    LATENCY = "latency"
    AVAILABILITY = "availability"
    DATA_QUALITY = "data_quality"
    CAPACITY = "capacity"
    OTHER = "other"


class AlertStatus(StrEnum):
    RECEIVED = "received"


class InvestigationStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    INCONCLUSIVE = "inconclusive"
    FAILED = "failed"


class AlertCreate(StrictModel):
    source: str = Field(min_length=1, max_length=100)
    external_id: str = Field(min_length=1, max_length=200)
    service: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9._:/-]+$")
    category: AnomalyCategory
    severity: Severity
    occurred_at: datetime
    summary: str = Field(min_length=1, max_length=2000)
    payload: dict[str, Any] = Field(default_factory=dict)

    @field_validator("occurred_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("occurred_at must include a timezone")
        return value.astimezone(timezone.utc)

    @field_validator("payload")
    @classmethod
    def limit_payload_size(cls, value: dict[str, Any]) -> dict[str, Any]:
        try:
            size = len(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
        except (TypeError, ValueError) as exc:
            raise ValueError("payload must contain JSON-compatible values") from exc
        if size > 16_384:
            raise ValueError("payload must be 16 KiB or smaller")
        return value


class AlertRead(StrictModel):
    id: UUID
    source: str
    external_id: str
    service: str
    category: AnomalyCategory
    severity: Severity
    occurred_at: datetime
    summary: str
    payload: dict[str, Any]
    status: AlertStatus
    received_at: datetime


class InvestigationCreate(StrictModel):
    alert_id: UUID
    time_window_seconds: int = Field(default=3600, ge=60, le=86_400)
    max_tool_calls: int = Field(default=10, ge=1, le=10)


class InvestigationRead(StrictModel):
    id: UUID
    alert_id: UUID
    status: InvestigationStatus
    time_window_start: datetime
    time_window_end: datetime
    max_tool_calls: int
    tool_call_count: int
    created_at: datetime


class EvidenceRead(StrictModel):
    id: UUID
    source_type: str
    source_ref: str
    observed_at: datetime
    summary: str
    polarity: str


class RcaReportRead(StrictModel):
    investigation_id: UUID
    outcome: InvestigationStatus
    root_cause_summary: str | None = None
    confidence: float | None = Field(default=None, ge=0, le=1)
    supporting_evidence: list[EvidenceRead] = Field(default_factory=list)
