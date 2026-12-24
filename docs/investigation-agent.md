# Investigation agent

Phase 7 adds a typed investigation planner and bounded evidence collector. It consumes `TriageContext`, produces hypotheses and constrained read requests, and associates returned evidence with its query, related hypotheses, service, and time offset from the alert.

## Plan

The rules planner starts with a recent service-change hypothesis and a service-local anomaly hypothesis. If triage has catalog-backed dependencies, it adds a dependency hypothesis and trace requests for up to three known dependencies. It requests a small mix of deployment, metric, log, and trace evidence within the triage time window.

An optional Claude planner can produce the same Pydantic plan shape. It has no tools. Its proposed operations are limited to `logs.search`, `metrics.read`, `traces.read`, and `deployments.list`; every service and time range is checked again by the dispatcher.

## Read-only connector boundary

Connectors are registered per fixed `ReadOperation`, and registration requires an explicit `read_only = True` declaration. The request schema contains only a service, bounded time window, anomaly category, bounded search terms, hypothesis IDs, and a result limit. It does not accept SQL, arbitrary URLs, HTTP methods, or arbitrary tool names.

Before dispatch, the agent checks that the service came from triage, the time range stays inside triage’s window, and a linked hypothesis expects that operation. Calls are counted at the dispatch boundary, failures count toward the limit, and the limit cannot exceed 10. Connector results must match the requested service, source type, and time window or they are rejected.

## Correlation and uncertainty

Each accepted evidence item retains source reference, service, timestamp, query ID, related hypothesis IDs, and seconds from the alert timestamp. Hypothesis coverage is reported as `evidence_gathered` or `no_evidence`; absence of results is not treated as proof that a hypothesis is false. The synthesis agent evaluates support and contradiction in Phase 8.

Phase 10 added monitoring and MCP connector implementations. The configured registry enables only operations with their endpoint settings; its default remains empty, so the agent returns an explicitly unconfigured attempt, zero tool calls, and no fabricated evidence when sources are absent. Phase 11 adds allowlisted HTTP paths, SQL read policy, role-scoped API access, and connector audit log records.
