# Synthesis and diagnosis agent

Phase 8 adds a typed evidence evaluator and RCA report. It compares investigation hypotheses against every evidence/hypothesis link, scores each hypothesis, and returns either `DIAGNOSED` or `INCONCLUSIVE`.

## Evidence evaluation

The optional Claude evaluator classifies each linked evidence item as supporting, contradicting, or neutral, with weak, moderate, or strong strength. The output must cover exactly the supplied evidence/hypothesis pairs. Invented IDs, missing judgments, duplicate pairs, or references outside the investigation produce `INCONCLUSIVE`.

The evaluator has no tools. Retrieved evidence and hypotheses are treated as untrusted data. The evaluator cannot set a final confidence score; the application computes it from validated classifications.

## Confidence rule

For each hypothesis, the score uses:

```text
balance = support_points / (support_points + contradiction_points)
strength = average points for supporting evidence
source_diversity = min(1.0, 0.70 + 0.15 × (distinct supporting source types - 1))
support_volume = min(1.0, 0.70 + 0.15 × (supporting evidence count - 1))
confidence = balance × strength × source_diversity × support_volume
```

Strength points are weak `0.25`, moderate `0.60`, and strong `1.0`. A diagnosis requires a score of at least `0.70`, at least two supporting evidence items, at least two distinct source types, and a unique leading hypothesis. Contradiction lowers the balance term. The score is a transparent project decision score; it is not empirically calibrated as a probability yet.

## Inconclusive conditions

The agent returns `INCONCLUSIVE` if evidence is absent, the evaluator is unconfigured or fails, the assessment is incomplete/out of scope, leading hypotheses tie, or the evidence fails the confidence/source/support thresholds. A leading candidate may be reported separately from a confirmed root cause. No evidence is not treated as evidence against a hypothesis.

Without Claude credentials, evidence-bearing investigations remain inconclusive with confidence `0`. This avoids converting raw connector summaries into a root cause without an evaluator. External model calls are not made during the test suite.
