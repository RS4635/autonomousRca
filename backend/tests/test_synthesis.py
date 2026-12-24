"""Synthesis scoring, evidence provenance, and inconclusive behavior tests."""

import unittest
from datetime import datetime, timezone
from uuid import uuid4

from app.agents.synthesis import SynthesisAgent
from app.schemas.investigation import (
    Hypothesis,
    InvestigationEvidence,
    InvestigationResult,
    ReadOperation,
)
from app.schemas.synthesis import (
    DiagnosisOutcome,
    EvidenceJudgment,
    EvidenceStance,
    EvidenceStrength,
    SynthesisAssessment,
    SynthesisMode,
)


class FakeReasoner:
    def __init__(self, judgments: list[EvidenceJudgment]) -> None:
        self.judgments = judgments

    def assess(self, investigation: InvestigationResult) -> SynthesisAssessment:
        del investigation
        return SynthesisAssessment(judgments=self.judgments)


class FailedReasoner:
    def assess(self, investigation: InvestigationResult) -> SynthesisAssessment:
        del investigation
        raise RuntimeError("provider error details should not be exposed")


def hypothesis(title: str) -> Hypothesis:
    return Hypothesis(
        title=title,
        statement=f"A recent {title.casefold()} event may explain the alert.",
        service="checkout-api",
        expected_operations=[ReadOperation.LOGS_SEARCH],
    )


def evidence(source_type: str, hypothesis_ids: list, summary: str = "Observed event") -> InvestigationEvidence:
    return InvestigationEvidence(
        query_id=uuid4(),
        operation=ReadOperation.LOGS_SEARCH,
        source_type=source_type,
        source_ref=f"fixture://{source_type}/{uuid4()}",
        service="checkout-api",
        observed_at=datetime(2026, 12, 24, 10, 25, tzinfo=timezone.utc),
        seconds_from_alert=-300,
        summary=summary,
        hypothesis_ids=hypothesis_ids,
    )


def investigation(
    hypotheses: list[Hypothesis],
    evidence_items: list[InvestigationEvidence],
) -> InvestigationResult:
    return InvestigationResult(
        alert_id=uuid4(),
        hypotheses=hypotheses,
        evidence=evidence_items,
        attempts=[],
        hypothesis_coverage=[],
        tool_call_count=0,
        tool_call_limit=10,
        budget_exhausted=False,
        planner_mode="rules",
    )


class SynthesisAgentTests(unittest.TestCase):
    def test_no_evidence_returns_explicit_inconclusive(self) -> None:
        candidate = hypothesis("service regression")
        report = SynthesisAgent().run(investigation([candidate], []))

        self.assertEqual(report.outcome, DiagnosisOutcome.INCONCLUSIVE)
        self.assertEqual(report.mode, SynthesisMode.NO_EVIDENCE)
        self.assertEqual(report.confidence, 0)
        self.assertIsNone(report.root_cause_hypothesis_id)

    def test_evidence_without_evaluator_is_not_misrepresented_as_a_diagnosis(self) -> None:
        candidate = hypothesis("deployment regression")
        item = evidence("deployments", [candidate.id])
        report = SynthesisAgent().run(investigation([candidate], [item]))

        self.assertEqual(report.outcome, DiagnosisOutcome.INCONCLUSIVE)
        self.assertEqual(report.mode, SynthesisMode.EVALUATOR_UNCONFIGURED)
        self.assertEqual(report.evidence_ids, [item.id])
        self.assertEqual(report.hypothesis_scores[0].confidence, 0)

    def test_independent_strong_evidence_can_confirm_a_hypothesis(self) -> None:
        leading = hypothesis("recent service deployment")
        alternative = hypothesis("upstream timeout")
        items = [
            evidence("logs", [leading.id], "Error rate increased after deploy"),
            evidence("metrics", [leading.id], "Latency rose after deploy"),
            evidence("deployments", [leading.id], "Service rollout overlapped alert"),
            evidence("traces", [alternative.id], "Upstream spans remain within baseline"),
        ]
        judgments = [
            EvidenceJudgment(
                evidence_id=item.id,
                hypothesis_id=item.hypothesis_ids[0],
                stance=(EvidenceStance.CONTRADICTS if item.source_type == "traces" else EvidenceStance.SUPPORTS),
                strength=EvidenceStrength.STRONG,
                rationale="The timestamped source result directly matches this hypothesis.",
            )
            for item in items
        ]
        report = SynthesisAgent(FakeReasoner(judgments)).run(investigation([leading, alternative], items))

        self.assertEqual(report.outcome, DiagnosisOutcome.DIAGNOSED)
        self.assertEqual(report.root_cause_hypothesis_id, leading.id)
        self.assertGreaterEqual(report.confidence, report.confidence_threshold)
        self.assertEqual(len(report.hypothesis_scores[0].source_types), 3)
        self.assertEqual(
            report.hypothesis_scores[0].supporting_evidence_ids,
            [item.id for item in items[:3]],
        )
        self.assertEqual(report.evidence_judgments, judgments)

    def test_single_source_cannot_pass_independent_evidence_threshold(self) -> None:
        candidate = hypothesis("local runtime issue")
        items = [evidence("logs", [candidate.id]) for _ in range(3)]
        judgments = [
            EvidenceJudgment(
                evidence_id=item.id,
                hypothesis_id=candidate.id,
                stance=EvidenceStance.SUPPORTS,
                strength=EvidenceStrength.STRONG,
                rationale="This log item directly supports the hypothesis.",
            )
            for item in items
        ]
        report = SynthesisAgent(FakeReasoner(judgments)).run(investigation([candidate], items))

        self.assertEqual(report.outcome, DiagnosisOutcome.INCONCLUSIVE)
        self.assertEqual(report.candidate_hypothesis_id, candidate.id)
        self.assertEqual(len(report.hypothesis_scores[0].source_types), 1)

    def test_contradictory_evidence_reduces_confidence_and_keeps_result_inconclusive(self) -> None:
        candidate = hypothesis("service regression")
        items = [
            evidence("logs", [candidate.id]),
            evidence("metrics", [candidate.id]),
            evidence("traces", [candidate.id]),
        ]
        judgments = [
            EvidenceJudgment(
                evidence_id=item.id,
                hypothesis_id=candidate.id,
                stance=(EvidenceStance.CONTRADICTS if item.source_type == "traces" else EvidenceStance.SUPPORTS),
                strength=EvidenceStrength.STRONG,
                rationale="This result directly bears on the proposed service regression.",
            )
            for item in items
        ]
        report = SynthesisAgent(FakeReasoner(judgments)).run(investigation([candidate], items))

        self.assertEqual(report.outcome, DiagnosisOutcome.INCONCLUSIVE)
        self.assertEqual(report.hypothesis_scores[0].contradicting_evidence_ids, [items[2].id])
        self.assertLess(report.confidence, report.confidence_threshold)

    def test_tied_hypotheses_remain_inconclusive(self) -> None:
        first, second = hypothesis("first service regression"), hypothesis("second service regression")
        items = [
            evidence("logs", [first.id]),
            evidence("metrics", [first.id]),
            evidence("logs", [second.id]),
            evidence("metrics", [second.id]),
        ]
        judgments = [
            EvidenceJudgment(
                evidence_id=item.id,
                hypothesis_id=item.hypothesis_ids[0],
                stance=EvidenceStance.SUPPORTS,
                strength=EvidenceStrength.STRONG,
                rationale="This result supports the associated hypothesis.",
            )
            for item in items
        ]
        report = SynthesisAgent(FakeReasoner(judgments)).run(investigation([first, second], items))

        self.assertEqual(report.outcome, DiagnosisOutcome.INCONCLUSIVE)
        self.assertEqual(report.mode, SynthesisMode.AMBIGUOUS)

    def test_incomplete_evidence_judgments_are_rejected(self) -> None:
        candidate = hypothesis("service regression")
        item = evidence("logs", [candidate.id])
        invented = EvidenceJudgment(
            evidence_id=uuid4(),
            hypothesis_id=candidate.id,
            stance=EvidenceStance.SUPPORTS,
            strength=EvidenceStrength.STRONG,
            rationale="This refers to an evidence ID not supplied to the evaluator.",
        )
        report = SynthesisAgent(FakeReasoner([invented])).run(investigation([candidate], [item]))

        self.assertEqual(report.outcome, DiagnosisOutcome.INCONCLUSIVE)
        self.assertEqual(report.mode, SynthesisMode.INVALID_ASSESSMENT)
        self.assertFalse(report.evidence_judgments)

    def test_provider_failure_returns_inconclusive_without_leaking_error(self) -> None:
        candidate = hypothesis("service regression")
        item = evidence("logs", [candidate.id])
        report = SynthesisAgent(FailedReasoner()).run(investigation([candidate], [item]))

        self.assertEqual(report.outcome, DiagnosisOutcome.INCONCLUSIVE)
        self.assertEqual(report.mode, SynthesisMode.MODEL_ERROR)
        self.assertNotIn("provider error details", str(report.model_dump()))

    def test_confidence_threshold_is_validated(self) -> None:
        with self.assertRaises(ValueError):
            SynthesisAgent(confidence_threshold=1.5)


if __name__ == "__main__":
    unittest.main()
