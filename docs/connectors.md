# Read-only connectors

Phase 10 adds connector contracts for Prometheus range queries, Loki log queries, and MCP tools configured for traces and deployment history. Phase 11 pins monitoring adapters to their exact paths and adds a SQLGlot read policy. The monitoring transport exposes only HTTP GET, requires HTTPS except for loopback development URLs, blocks cross-origin redirects, applies a timeout and response size cap, and does not include URL, credentials, or response content in connector errors.

Prometheus query templates are fixed by anomaly category. Loki queries are scoped to the requested service and investigation window, with terms escaped before inclusion; common inline secret assignments are redacted from returned log summaries. Both endpoints return normalized evidence records. The MCP adapter uses the official Python SDK v2 client over Streamable HTTP. It calls only the configured tool name associated with its fixed operation and passes service, time window, category, search terms, and result limit. It refuses tools that do not declare `readOnlyHint`; that MCP annotation is an untrusted hint and is only an additional gate. It is not proof that a server is safe.

Only configure trusted source endpoints and dedicated read-only credentials. Enforce permissions at the source and network layers as well as in this application. Connector implementations are synchronous at the investigation-agent boundary, so MCP calls use a short-lived async client context per call. See [security.md](security.md) for API roles, database source-role setup, and deployment controls.

All variables are optional and blank in `.env.example`; the configured registry is empty unless a source URL and, for MCP, a fixed operation tool name are set. `MockReadOnlyConnector` is an explicitly marked fixture connector and is never registered automatically. No live endpoint or credential is included in this repository. Prometheus metric names and labels are example conventions and may need adjustment to match local instrumentation.

## Configuration

Set `PROMETHEUS_URL` and optionally `PROMETHEUS_READ_TOKEN`; set `LOKI_URL` and optionally `LOKI_READ_TOKEN`. For MCP, set `MCP_ENDPOINT`, optionally `MCP_BEARER_TOKEN`, and fixed tool names in `MCP_TRACES_TOOL` and/or `MCP_DEPLOYMENTS_TOOL`. Use source credentials that cannot write, delete, or change configuration.

## MCP SDK reference

The adapter follows the SDK v2 `Client`, Streamable HTTP transport, tool discovery, and structured tool result APIs described in the [official Python SDK documentation](https://py.sdk.modelcontextprotocol.io/v2/) and [transport guide](https://github.com/modelcontextprotocol/python-sdk/blob/main/docs/client/transports.md). MCP tool annotations are informational and untrusted; see the [ToolAnnotations API](https://py.sdk.modelcontextprotocol.io/api/mcp_types/ToolAnnotations/).
