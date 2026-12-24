"""LangGraph orchestration for triage, investigation, and synthesis."""

from typing import Any
from uuid import UUID, uuid4

from langgraph.graph import END, START, StateGraph

from app.agents.investigation import InvestigationAgent, create_investigation_agent
from app.agents.synthesis import SynthesisAgent, create_synthesis_agent
from app.agents.triage import TriageAgent, create_triage_agent
from app.schemas.api import AlertRead
from app.schemas.workflow import WorkflowResult
from app.graph.state import RCAWorkflowState


class RCAWorkflow:
    """A single bounded LangGraph execution over the three specialized agents."""

    def __init__(
        self,
        triage_agent: TriageAgent,
        investigation_agent: InvestigationAgent,
        synthesis_agent: SynthesisAgent,
        checkpointer: Any | None = None,
    ) -> None:
        self.triage_agent = triage_agent
        self.investigation_agent = investigation_agent
        self.synthesis_agent = synthesis_agent

        builder = StateGraph(RCAWorkflowState)
        builder.add_node("triage", self._run_triage)
        builder.add_node("investigation", self._run_investigation)
        builder.add_node("synthesis", self._run_synthesis)
        builder.add_edge(START, "triage")
        builder.add_edge("triage", "investigation")
        builder.add_edge("investigation", "synthesis")
        builder.add_edge("synthesis", END)
        self.graph = builder.compile(checkpointer=checkpointer)

    def _run_triage(self, state: RCAWorkflowState) -> dict[str, object]:
        alert = state.get("alert")
        if alert is None:
            raise ValueError("workflow state is missing an alert")
        return {"triage_context": self.triage_agent.run(alert)}

    def _run_investigation(self, state: RCAWorkflowState) -> dict[str, object]:
        context = state.get("triage_context")
        if context is None:
            raise ValueError("workflow state is missing triage context")
        return {
            "investigation_result": self.investigation_agent.run(
                context,
                max_tool_calls=state.get("max_tool_calls", 10),
            )
        }

    def _run_synthesis(self, state: RCAWorkflowState) -> dict[str, object]:
        result = state.get("investigation_result")
        if result is None:
            raise ValueError("workflow state is missing investigation results")
        return {
            "report": self.synthesis_agent.run(
                result,
                investigation_id=state.get("investigation_id"),
            )
        }

    def run(
        self,
        alert: AlertRead,
        investigation_id: UUID | None = None,
        max_tool_calls: int = 10,
    ) -> WorkflowResult:
        if not 1 <= max_tool_calls <= 10:
            raise ValueError("max_tool_calls must be between 1 and 10")
        run_id = investigation_id or uuid4()
        final_state = self.graph.invoke(
            {
                "alert": alert,
                "investigation_id": run_id,
                "max_tool_calls": max_tool_calls,
            },
            config={
                "recursion_limit": 4,
                "configurable": {"thread_id": str(run_id)},
            },
        )
        return WorkflowResult(
            investigation_id=run_id,
            alert_id=alert.id,
            status="completed",
            triage=final_state["triage_context"],
            investigation=final_state["investigation_result"],
            report=final_state["report"],
        )


def create_rca_workflow(checkpointer: Any | None = None) -> RCAWorkflow:
    """Build the default workflow from settings and configured read-only connectors."""
    return RCAWorkflow(
        triage_agent=create_triage_agent(),
        investigation_agent=create_investigation_agent(),
        synthesis_agent=create_synthesis_agent(),
        checkpointer=checkpointer,
    )
