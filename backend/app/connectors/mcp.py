"""MCP adapter with fixed tool names and an independent read-only hint gate."""

import anyio
from contextlib import asynccontextmanager
from typing import Any, Callable
from urllib.parse import urlsplit

from app.connectors.http import ConnectorError
from app.schemas.investigation import EvidenceArtifact, EvidenceQuery, ReadOperation


class McpReadConnector:
    read_only = True

    def __init__(self, endpoint: str, operation: ReadOperation, tool_name: str,
                 bearer_token: str | None = None,
                 client_factory: Callable[[], Any] | None = None) -> None:
        if not endpoint or not tool_name or not tool_name.strip():
            raise ValueError("MCP endpoint and fixed tool name are required")
        parsed = urlsplit(endpoint)
        if parsed.scheme not in {"https", "http"} or not parsed.hostname:
            raise ValueError("MCP endpoint must use HTTPS or loopback HTTP")
        if parsed.scheme == "http" and parsed.hostname not in {"localhost", "127.0.0.1", "::1"}:
            raise ValueError("non-loopback MCP endpoints must use HTTPS")
        if parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValueError("MCP endpoint cannot contain credentials, query, or fragment")
        self.endpoint, self.operation, self.tool_name = endpoint, operation, tool_name.strip()
        self.bearer_token, self.client_factory = bearer_token, client_factory

    def execute(self, request: EvidenceQuery) -> list[EvidenceArtifact]:
        if request.operation != self.operation:
            raise ConnectorError("mcp_operation_mismatch")
        return anyio.run(self._execute, request)

    async def _execute(self, request: EvidenceQuery) -> list[EvidenceArtifact]:
        factory = self.client_factory or self._default_client
        try:
            async with factory() as client:
                tools = await client.list_tools()
                entries = getattr(tools, "tools", tools)
                match = next((tool for tool in entries if getattr(tool, "name", None) == self.tool_name), None)
                annotations = getattr(match, "annotations", None) if match is not None else None
                if match is None or getattr(annotations, "read_only_hint", None) is not True:
                    raise ConnectorError("mcp_tool_not_declared_read_only")
                result = await client.call_tool(self.tool_name, {
                    "service": request.service, "start": request.start.isoformat(),
                    "end": request.end.isoformat(), "category": request.category.value,
                    "search_terms": request.search_terms, "limit": request.limit,
                })
                if getattr(result, "is_error", False):
                    raise ConnectorError("mcp_tool_failed")
                data = getattr(result, "structured_content", None)
                if not isinstance(data, dict) or not isinstance(data.get("items"), list):
                    raise ConnectorError("mcp_invalid_result")
                return [EvidenceArtifact.model_validate(item) for item in data["items"][:request.limit]]
        except ConnectorError:
            raise
        except Exception as exc:
            raise ConnectorError("mcp_request_failed") from exc

    def _default_client(self):
        try:
            from mcp import Client
            from mcp.client.streamable_http import streamable_http_client
            import httpx2
        except ImportError as exc:
            raise ConnectorError("mcp_sdk_unavailable") from exc

        @asynccontextmanager
        async def transport_context():
            headers = {"Authorization": f"Bearer {self.bearer_token}"} if self.bearer_token else {}
            async with httpx2.AsyncClient(headers=headers, timeout=10.0) as http_client:
                async with streamable_http_client(self.endpoint, http_client=http_client) as transport:
                    async with Client(transport) as client:
                        yield client
        return transport_context()
