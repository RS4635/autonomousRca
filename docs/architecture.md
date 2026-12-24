# Autonomous RCA Platform Architecture

## Purpose and source requirements

This document records Phase 1 architecture for the Autonomous Root Cause Analysis platform. The source documents are `Requirements .pdf` and `Tech stack.pdf`, provided by the project owner. The owner’s accompanying project brief adds implementation constraints including React, TypeScript, Tailwind CSS, Recharts, PostgreSQL, Redis, Docker Compose, a default maximum of 10 tool calls per investigation, and phase-by-phase approval.

The system accepts abnormal signals from live data platforms, investigates evidence across connected systems, and returns an evidence-based root cause diagnosis with a confidence level. It must remain read only in all connected systems and must return `INCONCLUSIVE` when the available evidence does not support a diagnosis.

## Architecture

The application is split into a frontend, API and event ingestion service, queue, investigation worker, read-only connector boundary, and application-owned PostgreSQL database. LangGraph coordinates a bounded stateful workflow. Deterministic policy code controls which connector operations execute; agent output alone cannot grant access or authorize a tool call.

```mermaid
flowchart LR
  Sources[Alert sources] -->|webhook or approved polling| API[FastAPI]
  API --> Queue[Redis queue]
  API --> AppDB[(Application PostgreSQL)]
  Queue --> Worker[Investigation worker]
  Worker --> Graph[LangGraph workflow]
  Graph --> Triage[Triage and context agent]
  Triage --> Investigation[Investigation agent]
  Investigation --> Policy[Allowlist and call budget]
  Policy --> Connectors[Read-only MCP / connector service]
  Connectors --> Observability[Logs, metrics, traces]
  Connectors --> Deploy[Git and deployment records]
  Connectors --> Metadata[Lineage and schema metadata]
  Connectors --> Investigation
  Investigation --> Synthesis[Synthesis and diagnosis agent]
  Synthesis --> AppDB
  API --> UI[React dashboard]
  UI --> API
  Worker -. telemetry .-> OTel[OpenTelemetry]
  OTel --> Monitoring[Prometheus / Grafana / Loki]
  Worker -. traces and evaluations .-> Evals[Langfuse or Arize Phoenix]
```

The application database is distinct from all production data sources. It stores alert intake, investigation state, tool-call audit records, evidence references, and reports. Connectors receive source-system credentials with read permissions only. The investigation worker does not receive remediation or deployment credentials.

## Agent workflow

1. **Triage and context** validates an abnormal signal, identifies the affected service and anomaly category, establishes an investigation time window, and identifies relevant dependencies. It emits a typed context object.
2. **Investigation** forms hypotheses and requests evidence through named, allowlisted connector operations. Each executed operation consumes from a shared per-investigation tool-call budget. Evidence is normalized with source, time, reference, summary, and relation to hypotheses.
3. **Synthesis and diagnosis** compares hypotheses against supporting and conflicting evidence, generates the structured report, and returns `INCONCLUSIVE` where evidence is insufficient.
4. **LangGraph routing** repeats investigation only when another useful read is available and the call budget allows it. It terminates at the budget or workflow limit and records the outcome.

Retrieved logs, commit messages, and other source content are untrusted data. They cannot alter the allowlist, credentials, workflow limits, or policy.

## Application data model

| Entity | Purpose and key fields |
| --- | --- |
| `alerts` | Incoming signal: ID, source, external ID, service, category, severity, occurrence time, payload, status. Deduplicate by source and external ID. |
| `investigations` | Bounded workflow: ID, alert ID, status, time window, tool-call limit/count, start and completion times. |
| `hypotheses` | Candidate cause: ID, investigation ID, statement, status, confidence, rationale. |
| `tool_calls` | Audit trail: ID, investigation ID, connector, operation, request summary, result reference, outcome, timing and duration. |
| `evidence` | Normalized evidence: ID, investigation ID, optional hypothesis ID, source type/reference, observation time, summary, supporting or conflicting polarity. |
| `rca_reports` | Final result: ID, investigation ID, outcome, root cause summary, confidence, structured/Markdown report, creation time. |
| `services` and `dependencies` | Optional service inventory and directed dependency relationships used for investigation context. |

Store application records and bounded evidence references in PostgreSQL. Keep large source payloads in their systems of origin where possible; apply access, redaction, and retention rules to any retained snippets.

## API outline

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `POST` | `/api/v1/alerts` | Validate, deduplicate, persist, and enqueue an incoming alert. |
| `GET` | `/api/v1/alerts` | List alerts with filters and pagination. |
| `GET` | `/api/v1/alerts/{id}` | Read alert details. |
| `POST` | `/api/v1/investigations` | Start an investigation for an existing alert; writes only to the application DB/queue. |
| `GET` | `/api/v1/investigations` | List investigation status. |
| `GET` | `/api/v1/investigations/{id}` | Read investigation state and hypotheses. |
| `GET` | `/api/v1/investigations/{id}/evidence` | Read evidence and provenance. |
| `GET` | `/api/v1/investigations/{id}/report` | Read the structured RCA report. |
| `GET` | `/health/live` | Process liveness. |
| `GET` | `/health/ready` | Dependency readiness. |

Validate API payloads and responses with Pydantic, authenticate and authorize callers, and use pagination and bounded responses. No route exposes a mutation operation against an investigated system.

## Read-only security architecture

- Provision dedicated source-system identities with only required `SELECT` or equivalent read permissions. Keep source credentials separate from the application database credentials.
- Parse and validate SQL with SQLGlot, allow only approved read queries, reject multiple statements and disallowed syntax, and apply timeouts, row limits, and schema restrictions. Database grants remain the enforcement boundary.
- Restrict HTTP connectors to approved GET operations and fixed destination hosts. Do not let an agent choose arbitrary URLs, methods, headers, or unrestricted query parameters.
- Put connectors behind a fixed operation registry. Deterministic policy checks operation name, arguments, investigation state, and remaining tool budget before dispatch.
- Enforce the default maximum of 10 tool calls in workflow state and again at the dispatch boundary. Retries count as calls.
- Isolate connector credentials and network access. Use least-privilege identities and secret management. Do not provide agents deployment or remediation credentials.
- Audit each connector invocation and outcome. Bound and redact returned data before storage or display.
- Application-owned investigation writes are allowed through a separate application DB identity; agents and connectors do not use that identity to access production systems.

## Technology choices and open decisions

| Area | Proposed initial choice | Alternatives named in the stack PDF |
| --- | --- | --- |
| Frontend | React, TypeScript, Tailwind CSS, Recharts | — |
| Agent orchestration | LangGraph with Python | LlamaIndex Workflows, CrewAI |
| LLM and structured output | Claude Sonnet with Pydantic; confirm exact model/version before integration | Gemini 2.5 Pro; GPT-4o; OpenAI o3-mini |
| API and queue | FastAPI and Redis | Kafka; AWS EventBridge; Celery |
| Connectors | MCP plus custom Python adapters where needed | Custom Python classes |
| Telemetry and data | OpenTelemetry, Prometheus, Grafana, Loki | Datadog, Splunk, Snowflake |
| Agent tracing/evaluation | Langfuse | Arize Phoenix, LangSmith |
| Read-only enforcement | Read-only IAM/DB roles, SQLGlot, explicit operation allowlist | OPA is listed as an additional policy option |
| Application state | PostgreSQL | — |
| Packaging | Docker and Docker Compose | — |

Redis is proposed for the initial queue because it is already in the owner’s required stack and is a straightforward fit for asynchronous intake. The PDFs do not settle Redis versus Kafka or the LLM provider/model version; confirm those before wiring production integrations.

## Development roadmap

1. Requirement analysis and architecture (this phase).
2. Project initialization and folder structure.
3. Frontend dashboard with clearly labelled mock data.
4. FastAPI backend and API endpoints.
5. PostgreSQL and Redis configuration.
6. Triage agent.
7. Investigation agent.
8. Synthesis and diagnosis agent.
9. LangGraph orchestration and bounded routing.
10. MCP and monitoring connectors, using labelled mocks until real services and credentials are available.
11. Read-only enforcement at database, connector, API, and infrastructure boundaries.
12. Frontend/backend integration.
13. Testing and debugging.
14. Docker configuration and deployment documentation.

## External dependencies and prerequisites

- Python runtime and dependency manager; Node.js and a package manager.
- Docker and Docker Compose.
- PostgreSQL and Redis.
- LLM provider account and API key for the selected model.
- Alert source and selected log, metric, trace, deployment, and metadata systems.
- Dedicated read-only credentials for each external source and separate application DB credentials.
- MCP servers or custom connector implementations for selected systems.
- Optional Langfuse or Arize Phoenix service and credentials.
- OpenTelemetry, Prometheus, Grafana, and Loki configuration and retention settings.
- Alert schema, service naming conventions, dependency map, time-window defaults, authorization model, and data retention/redaction rules.

Until a service is available and credentials are configured, its connector must be labelled as a mock. No external integration should be described as operational until it has been configured and verified.
