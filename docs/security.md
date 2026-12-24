# Phase 11 security boundaries

Security checks are enforced at the API, connector, and SQL execution layers. The deployment environment must provide the final network and identity controls; no example configuration here grants access to a live source.

## API authentication and authorization

`API_READ_TOKEN` can read alerts, investigations, evidence, and reports. `API_INGEST_TOKEN` can submit alerts. `API_OPERATOR_TOKEN` can read all API resources and create investigations. Each token is independent, compared in constant time, and read from `SecretStr` settings. A protected route returns `503` when its role has no configured token, `401` when a token is missing, and `403` when a valid token lacks that role. Production settings require an operator token. `/health/live` and `/health/ready` remain public for probes and must be protected by the deployment network when probe details are sensitive.

Generate distinct high-entropy values with a secret manager, deliver them over TLS, rotate them, and never put them in source control or logs. The current API uses shared bearer tokens; it does not provide user identity, per-tenant data isolation, or token revocation beyond rotation. Put it behind an identity-aware gateway when those controls are required.

## SQL source boundary

`ReadOnlySqlPolicy` parses PostgreSQL SQL with SQLGlot and accepts exactly one `SELECT`. It rejects writes, locking reads, unapproved tables, and functions outside a small allowlist, then caps the query row limit. `ReadOnlySqlExecutor` requires a PostgreSQL engine and opens a transaction with `SET TRANSACTION READ ONLY`, a local statement timeout, and rollback on completion. Values must be passed as bound parameters. SQL source credentials must use a separate least-privilege identity. The example provisioning script is [source_readonly_role.example.sql](../ops/postgres/source_readonly_role.example.sql); replace its sample database, schema, and table names before use and set its password through secret management.

The SQL guard is a defense in depth layer. PostgreSQL grants remain authoritative, and source functions can have side effects; only reviewed queries and approved functions should be allowed. Application-owned PostgreSQL uses its own credential because it must persist alert and investigation records. Never reuse that identity for investigated production databases.

## Connector and call boundary

Prometheus and Loki use fixed paths and HTTP GET only, with HTTPS required outside loopback. The HTTP client caps timeout and response size and rejects cross-origin redirects. MCP tools are chosen from configured operation-specific names; the returned `readOnlyHint` is only an untrusted supplemental signal. Configure a trusted MCP server with credentials restricted to the exact source reads needed. Prompts and MCP annotations are not enforcement boundaries.

The investigation dispatcher retains its ten-call maximum, validates service and time scope, and logs connector operation, service, query ID, call number, and result count without logging credentials, query terms, or source content. Ship these structured application logs to an access-controlled, retained log sink to keep an operational audit trail.

## Deployment boundary

- Bind development services to loopback. In deployment, place the API behind TLS termination and an authenticated ingress; expose only required ports.
- Apply default-deny egress from the API/worker. Allow only the configured database, Redis, LLM, telemetry, and approved connector destinations. Restrict connector DNS and IP targets at the egress layer.
- Run the API and worker as non-root with a read-only root filesystem where practical, dropped Linux capabilities, resource limits, and secrets mounted through the deployment secret manager.
- Keep the source-read-only database role separate from the application database role. Do not mount deployment credentials into the RCA worker.
- Restrict CORS to the dashboard origin. CORS is not authentication and does not replace bearer-token checks.
- Keep health endpoints reachable only by the orchestrator where possible; `/health/ready` reports dependency availability.
- Back up the application database and define retention/redaction for evidence summaries and audit logs before production use.

These controls describe the deployment contract. Phase 14 adds container packaging; no production infrastructure has been deployed or verified as part of Phase 11.
