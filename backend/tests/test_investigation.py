"""Read-only investigation planning, call budget, and evidence correlation tests."""

import unittest
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from app.agents.investigation import (
    ConnectorRegistry,
    InvestigationAgent,
    build_rules_plan,
)
from app.schemas.api import AnomalyCategory, Severity
from app.schemas.investigation import (
    EvidenceArtifact,
    EvidenceQuery,
    Hypothesis,
    InvestigationPlan,
    ReadOperation,
    ToolAttemptStatus,
)
from app.schemas.triage import DependencyDirection, ServiceDependency, TriageContext


def context_with_dependencies() -> TriageContext:
    window_end = datetime(2026, 12, 24, 10, 30, tzinfo=timezone.utc)
    return TriageContext(
        alert_id=uuid4(),
        affected_service="checkout-api",
        anomaly_category=AnomalyCategory.LATENCY,
        severity=Severity.HIGH,
        investigation_window_start=window_end - timedelta(minutes=30),
        investigation_window_end=window_end,
        related_dependencies=[
            ServiceDependency(service="payments-api", direction=DependencyDirection.DOWNSTREAM),
        ],
        dependency_status="available",
        dependency_source="test-fixture",
        summary="Investigate checkout API latency.",
        lookback_seconds=1800,
        agent_mode="rules",
    )


class FakeConnector:
    def __init__(self, operation: ReadOperation, count: int = 1) -> None:
        self.operation = operation
        self.read_only = True
        self.count = count
        self.calls = 0

    def execute(self, request: EvidenceQuery) -> list[EvidenceArtifact]:
        self.calls += 1
        source_type = {
            ReadOperation.LOGS_SEARCH: "logs",
            ReadOperation.METRICS_READ: "metrics",
            ReadOperation.TRACES_READ: "traces",
            ReadOperation.DEPLOYMENTS_LIST: "deployment",
        }[request.operation]
        return [
            EvidenceArtifact(
                source_type=source_type,
                source_ref=f"fixture://{source_type}/{index}",
                service=request.service,
                observed_at=request.end - timedelta(seconds=60),
                summary=f"Fixture evidence item {index}",
            )
            for index in range(self.count)
        ]


class FixedPlanner:
    def __init__(self, plan: InvestigationPlan) -> None:
        self._plan = plan

    def plan(self, context: TriageContext) -> InvestigationPlan:
        del context
        return self._plan


class InvestigationAgentTests(unittest.TestCase):
    def test_default_plan_uses_only_typed_read_operations_and_known_services(self) -> None:
        context = context_with_dependencies()
        plan = build_rules_plan(context)
        allowed_services = {context.affected_service, "payments-api"}

        self.assertTrue(plan.requests)
        self.assertTrue(all(request.service in allowed_services for request in plan.requests))
        self.assertTrue(all(request.operation in ReadOperation for request in plan.requests))
        self.assertLessEqual(len(plan.requests), 10)

    def test_registry_rejects_connector_without_read_only_declaration(self) -> None:
        connector = FakeConnector(ReadOperation.LOGS_SEARCH)
        connector.read_only = False
        with self.assertRaises(ValueError):
            ConnectorRegistry([connector])

    def test_unconfigured_connectors_produce_no_fabricated_evidence(self) -> None:
        result = InvestigationAgent().run(context_with_dependencies())

        self.assertEqual(result.tool_call_count, 0)
        self.assertEqual(result.evidence, [])
        self.assertTrue(all(item.status == ToolAttemptStatus.UNCONFIGURED for item in result.attempts))
        self.assertTrue(all(item.status == "no_evidence" for item in result.hypothesis_coverage))

    def test_registered_read_connector_results_link_to_hypothesis_and_timeline(self) -> None:
        context = context_with_dependencies()
        connector = FakeConnector(ReadOperation.LOGS_SEARCH)
        result = InvestigationAgent(ConnectorRegistry([connector])).run(context)

        self.assertEqual(connector.calls, 1)
        self.assertEqual(result.tool_call_count, 1)
        self.assertEqual(len(result.evidence), 1)
        evidence = result.evidence[0]
        self.assertEqual(evidence.service, "checkout-api")
        self.assertEqual(evidence.seconds_from_alert, -60)
        self.assertTrue(evidence.hypothesis_ids)
        self.assertEqual(
            next(item for item in result.attempts if item.operation == ReadOperation.LOGS_SEARCH).status,
            ToolAttemptStatus.COMPLETED,
        )

    def test_dispatcher_stops_after_configured_maximum_of_ten_calls(self) -> None:
        context = context_with_dependencies()
        hypothesis = Hypothesis(
            title="Local log anomaly",
            statement="The service logs contain evidence associated with the alert.",
            service="checkout-api",
            expected_operations=[ReadOperation.LOGS_SEARCH],
        )
        requests = [
            EvidenceQuery(
                operation=ReadOperation.LOGS_SEARCH,
                service="checkout-api",
                start=context.investigation_window_start,
                end=context.investigation_window_end,
                category=context.anomaly_category,
                hypothesis_ids=[hypothesis.id],
            )
            for _ in range(12)
        ]
        connector = FakeConnector(ReadOperation.LOGS_SEARCH, count=0)
        agent = InvestigationAgent(
            connector_registry=ConnectorRegistry([connector]),
            planner=FixedPlanner(InvestigationPlan(hypotheses=[hypothesis], requests=requests)),
        )

        result = agent.run(context, max_tool_calls=3)

        self.assertEqual(connector.calls, 3)
        self.assertEqual(result.tool_call_count, 3)
        self.assertTrue(result.budget_exhausted)
        self.assertEqual(
            sum(attempt.status == ToolAttemptStatus.BUDGET_EXHAUSTED for attempt in result.attempts),
            9,
        )

    def test_request_for_unknown_service_is_blocked_before_dispatch(self) -> None:
        context = context_with_dependencies()
        hypothesis = Hypothesis(
            title="Unapproved service",
            statement="A service outside the triage context may be involved.",
            service="unknown-service",
            expected_operations=[ReadOperation.LOGS_SEARCH],
        )
        request = EvidenceQuery(
            operation=ReadOperation.LOGS_SEARCH,
            service="unknown-service",
            start=context.investigation_window_start,
            end=context.investigation_window_end,
            category=context.anomaly_category,
            hypothesis_ids=[hypothesis.id],
        )
        connector = FakeConnector(ReadOperation.LOGS_SEARCH)
        result = InvestigationAgent(
            ConnectorRegistry([connector]),
            FixedPlanner(InvestigationPlan(hypotheses=[hypothesis], requests=[request])),
        ).run(context)

        self.assertEqual(connector.calls, 0)
        self.assertEqual(result.attempts[0].status, ToolAttemptStatus.BLOCKED)
        self.assertEqual(result.attempts[0].error_code, "service_not_in_triage_context")

    def test_query_outside_time_window_is_blocked_before_dispatch(self) -> None:
        context = context_with_dependencies()
        plan = build_rules_plan(context)
        request = plan.requests[0].model_copy(
            update={"start": context.investigation_window_start - timedelta(seconds=1)}
        )
        connector = FakeConnector(ReadOperation.DEPLOYMENTS_LIST)
        result = InvestigationAgent(
            ConnectorRegistry([connector]),
            FixedPlanner(InvestigationPlan(hypotheses=plan.hypotheses, requests=[request])),
        ).run(context)

        self.assertEqual(connector.calls, 0)
        self.assertEqual(result.attempts[0].status, ToolAttemptStatus.BLOCKED)
        self.assertEqual(result.attempts[0].error_code, "query_outside_triage_bounds")

    def test_connector_evidence_outside_requested_scope_is_rejected(self) -> None:
        context = context_with_dependencies()

        class OutOfWindowConnector(FakeConnector):
            def execute(self, request: EvidenceQuery) -> list[EvidenceArtifact]:
                self.calls += 1
                return [
                    EvidenceArtifact(
                        source_type="logs",
                        source_ref="fixture://logs/out-of-range",
                        service=request.service,
                        observed_at=request.end + timedelta(seconds=1),
                        summary="Out-of-window result",
                    )
                ]

        connector = OutOfWindowConnector(ReadOperation.LOGS_SEARCH)
        result = InvestigationAgent(ConnectorRegistry([connector])).run(context)
        attempt = next(item for item in result.attempts if item.operation == ReadOperation.LOGS_SEARCH)

        self.assertEqual(connector.calls, 1)
        self.assertEqual(attempt.status, ToolAttemptStatus.BLOCKED)
        self.assertEqual(attempt.error_code, "connector_result_outside_request_scope")
        self.assertFalse(result.evidence)


if __name__ == "__main__":
    unittest.main()
