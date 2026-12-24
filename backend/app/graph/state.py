"""Typed shared state passed between LangGraph nodes."""

from typing import TypedDict
from uuid import UUID

from app.schemas.api import AlertRead
from app.schemas.investigation import InvestigationResult
from app.schemas.synthesis import SynthesisReport
from app.schemas.triage import TriageContext


class RCAWorkflowState(TypedDict, total=False):
    alert: AlertRead
    investigation_id: UUID
    max_tool_calls: int
    triage_context: TriageContext
    investigation_result: InvestigationResult
    report: SynthesisReport
