"""Build only explicitly configured connector operations."""

from app.agents.investigation import ConnectorRegistry
from app.connectors.http import GetOnlyJsonClient
from app.connectors.mcp import McpReadConnector
from app.connectors.monitoring import LokiRangeConnector, PrometheusRangeConnector
from app.core.config import Settings
from app.schemas.investigation import ReadOperation


def create_configured_connector_registry(settings: Settings) -> ConnectorRegistry:
    connectors = []
    if settings.prometheus_url:
        token = settings.prometheus_read_token.get_secret_value() if settings.prometheus_read_token else None
        connectors.append(PrometheusRangeConnector(GetOnlyJsonClient(
            settings.prometheus_url, token, allowed_paths=frozenset({"api/v1/query_range"})
        )))
    if settings.loki_url:
        token = settings.loki_read_token.get_secret_value() if settings.loki_read_token else None
        connectors.append(LokiRangeConnector(GetOnlyJsonClient(
            settings.loki_url, token, allowed_paths=frozenset({"loki/api/v1/query_range"})
        )))
    if settings.mcp_endpoint and settings.mcp_traces_tool:
        token = settings.mcp_bearer_token.get_secret_value() if settings.mcp_bearer_token else None
        connectors.append(McpReadConnector(settings.mcp_endpoint, ReadOperation.TRACES_READ,
                                           settings.mcp_traces_tool, token))
    if settings.mcp_endpoint and settings.mcp_deployments_tool:
        token = settings.mcp_bearer_token.get_secret_value() if settings.mcp_bearer_token else None
        connectors.append(McpReadConnector(settings.mcp_endpoint, ReadOperation.DEPLOYMENTS_LIST,
                                           settings.mcp_deployments_tool, token))
    return ConnectorRegistry(connectors)
