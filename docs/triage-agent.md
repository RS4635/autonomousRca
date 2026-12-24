# Triage agent

Phase 6 adds the first specialized agent as a typed, independently testable component. It converts a validated alert into investigation context; LangGraph orchestration and automatic invocation are added in Phase 9.

## Input and output

`TriageAgent.run(AlertRead)` returns a `TriageContext` containing the affected service, normalized anomaly category, severity, investigation start/end, catalog-backed related services, dependency data status, a short summary, and the selected lookback window.

## Default rules

When a category is supplied, triage preserves it. If the category is `other`, a conservative keyword classifier checks the alert summary for data quality, availability, capacity, latency, and error-rate signals. An unmatched alert remains `other`.

Default lookback windows are 30 minutes for latency/errors/other, 60 minutes for availability/capacity, and 120 minutes for data-quality signals. The end of the window is the alert timestamp. Any model-suggested window is validated between 5 minutes and 24 hours.

The default dependency catalog is explicitly `unconfigured` and returns no relationships. `StaticDependencyCatalog` is available for a configured inventory or test fixture. If an optional reasoner is used, it can select only names from that catalog; unknown model-generated names are dropped.

## Optional Claude reasoner

Set both `ANTHROPIC_API_KEY` and `ANTHROPIC_MODEL` to enable the Claude adapter, and install the optional backend extra with `python -m pip install -e ".[anthropic]"`. With both values absent, the agent uses deterministic rules. Setting only one is a configuration error.

The adapter has no bound tools. It receives only alert metadata, the short summary, and known dependency names; it does not receive the raw alert payload. Alert text is treated as untrusted data, and structured output is validated by Pydantic before use.

## Current boundary

This phase does not call external monitoring systems and does not invoke the triage agent from the API. There is no configured live service inventory or Claude key in the project. Those integrations remain labelled/unconfigured until credentials and connector work are available.
