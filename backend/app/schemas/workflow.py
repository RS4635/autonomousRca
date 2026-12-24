"""Public result shape for a complete three-agent workflow run."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.schemas.investigation import InvestigationResult
from app.schemas.synthesis import SynthesisReport
from app.schemas.triage import TriageContext


class WorkflowResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    investigation_id: UUID
    alert_id: UUID
    status: Literal["completed"]
    triage: TriageContext
    investigation: InvestigationResult
    report: SynthesisReport
