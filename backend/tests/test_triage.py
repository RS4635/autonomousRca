"""Triage agent policy, dependency boundary, and output checks."""

import unittest
from datetime import datetime, timezone
from uuid import uuid4

from app.agents.triage import (
    StaticDependencyCatalog,
    TriageAgent,
    create_triage_agent,
)
from app.core.config import Settings
from app.schemas.api import AlertRead, AlertStatus, AnomalyCategory, Severity
from app.schemas.triage import (
    DependencyDirection,
    DependencyStatus,
    ServiceDependency,
    TriageAssessment,
)


class FakeReasoner:
    def assess(self, alert: AlertRead, known_dependencies: list[ServiceDependency]) -> TriageAssessment:
        del alert, known_dependencies
        return TriageAssessment(
            category=AnomalyCategory.LATENCY,
            lookback_seconds=900,
            summary="Investigate the latency increase and nearby dependency changes.",
            relevant_dependencies=["payments-api", "fabricated-service"],
        )


class TriageAgentTests(unittest.TestCase):
    @staticmethod
    def alert(category: AnomalyCategory = AnomalyCategory.LATENCY) -> AlertRead:
        occurred = datetime(2026, 12, 24, 10, 30, tzinfo=timezone.utc)
        return AlertRead(
            id=uuid4(),
            source="prometheus",
            external_id="alert-triage-1",
            service="checkout-api",
            category=category,
            severity=Severity.HIGH,
            occurred_at=occurred,
            summary="p95 latency is above threshold",
            payload={"example": "not sent to the reasoner"},
            status=AlertStatus.RECEIVED,
            received_at=occurred,
        )

    def test_rules_choose_bounded_category_specific_window(self) -> None:
        context = TriageAgent().run(self.alert(AnomalyCategory.DATA_QUALITY))

        self.assertEqual(context.agent_mode, "rules")
        self.assertEqual(context.lookback_seconds, 7200)
        self.assertEqual(context.investigation_window_end, self.alert().occurred_at)
        self.assertEqual(context.investigation_window_start, datetime(2026, 12, 24, 8, 30, tzinfo=timezone.utc))
        self.assertEqual(context.anomaly_category, AnomalyCategory.DATA_QUALITY)

    def test_unconfigured_catalog_does_not_fabricate_dependencies(self) -> None:
        context = TriageAgent().run(self.alert())

        self.assertEqual(context.dependency_status, DependencyStatus.UNCONFIGURED)
        self.assertIsNone(context.dependency_source)
        self.assertEqual(context.related_dependencies, [])

    def test_other_category_uses_alert_text_for_conservative_classification(self) -> None:
        alert = self.alert(AnomalyCategory.OTHER).model_copy(
            update={"summary": "Inventory data freshness is delayed and missing data was detected"}
        )
        context = TriageAgent().run(alert)

        self.assertEqual(context.anomaly_category, AnomalyCategory.DATA_QUALITY)
        self.assertEqual(context.lookback_seconds, 7200)

    def test_reasoner_can_only_select_known_dependency_names(self) -> None:
        catalog = StaticDependencyCatalog(
            {
                "checkout-api": [
                    ServiceDependency(service="payments-api", direction=DependencyDirection.DOWNSTREAM),
                    ServiceDependency(service="orders-db", direction=DependencyDirection.UPSTREAM),
                ]
            },
            source="test-fixture",
        )
        context = TriageAgent(dependency_catalog=catalog, reasoner=FakeReasoner()).run(self.alert())

        self.assertEqual(context.agent_mode, "model")
        self.assertEqual([item.service for item in context.related_dependencies], ["payments-api"])
        self.assertEqual(context.dependency_source, "test-fixture")

    def test_provider_configuration_falls_back_only_when_both_values_are_absent(self) -> None:
        self.assertEqual(create_triage_agent(Settings()).run(self.alert()).agent_mode, "rules")
        with self.assertRaises(ValueError):
            create_triage_agent(Settings(anthropic_model="claude-sonnet"))

    def test_reasoner_assessment_rejects_out_of_range_lookback(self) -> None:
        with self.assertRaises(ValueError):
            TriageAssessment(
                category=AnomalyCategory.LATENCY,
                lookback_seconds=100_000,
                summary="Invalid lookback",
            )


if __name__ == "__main__":
    unittest.main()
