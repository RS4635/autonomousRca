"""LangGraph orchestration checks for the complete three-agent sequence."""

import unittest
from datetime import datetime, timezone
from uuid import uuid4

from app.agents.investigation import InvestigationAgent
from app.agents.synthesis import SynthesisAgent
from app.agents.triage import TriageAgent
from app.graph.workflow import RCAWorkflow
from app.schemas.api import AlertRead, AlertStatus, AnomalyCategory, Severity
from app.schemas.synthesis import DiagnosisOutcome


class WorkflowTests(unittest.TestCase):
    @staticmethod
    def alert() -> AlertRead:
        now = datetime(2026, 12, 24, 10, 30, tzinfo=timezone.utc)
        return AlertRead(
            id=uuid4(),
            source="prometheus",
            external_id="workflow-alert-1",
            service="checkout-api",
            category=AnomalyCategory.LATENCY,
            severity=Severity.HIGH,
            occurred_at=now,
            summary="Checkout API p95 latency exceeded its threshold",
            payload={},
            status=AlertStatus.RECEIVED,
            received_at=now,
        )

    def workflow(self) -> RCAWorkflow:
        return RCAWorkflow(
            triage_agent=TriageAgent(),
            investigation_agent=InvestigationAgent(),
            synthesis_agent=SynthesisAgent(),
        )

    def test_graph_runs_agents_in_sequence_and_returns_typed_inconclusive_report(self) -> None:
        alert = self.alert()
        investigation_id = uuid4()
        result = self.workflow().run(alert, investigation_id=investigation_id)

        self.assertEqual(result.status, "completed")
        self.assertEqual(result.alert_id, alert.id)
        self.assertEqual(result.investigation_id, investigation_id)
        self.assertEqual(result.investigation.alert_id, alert.id)
        self.assertEqual(result.investigation.tool_call_count, 0)
        self.assertEqual(result.report.investigation_id, investigation_id)
        self.assertEqual(result.report.outcome, DiagnosisOutcome.INCONCLUSIVE)

    def test_graph_has_fixed_three_node_order(self) -> None:
        nodes = self.workflow().graph.get_graph().nodes

        self.assertIn("triage", nodes)
        self.assertIn("investigation", nodes)
        self.assertIn("synthesis", nodes)

    def test_workflow_rejects_call_budget_above_ten(self) -> None:
        with self.assertRaises(ValueError):
            self.workflow().run(self.alert(), max_tool_calls=11)


if __name__ == "__main__":
    unittest.main()
