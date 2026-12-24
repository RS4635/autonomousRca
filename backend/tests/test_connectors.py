"""Offline connector tests; no monitoring or MCP service is contacted."""

import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch
from sqlalchemy import create_engine

from app.connectors.http import GetOnlyJsonClient
from app.connectors.mcp import McpReadConnector
from app.connectors.mock import MockReadOnlyConnector
from app.connectors.monitoring import LokiRangeConnector, PrometheusRangeConnector
from app.connectors.registry import create_configured_connector_registry
from app.connectors.readonly_sql import ReadOnlySqlPolicy
from app.api.security import require_api_role
from app.core.config import Settings
from app.schemas.api import AnomalyCategory
from app.schemas.investigation import EvidenceArtifact, EvidenceQuery, ReadOperation


def request(operation=ReadOperation.METRICS_READ):
    end = datetime.now(timezone.utc)
    return EvidenceQuery(operation=operation, service="checkout-api", start=end - timedelta(minutes=5),
        end=end, category=AnomalyCategory.LATENCY, search_terms=["timeout"], hypothesis_ids=["00000000-0000-0000-0000-000000000001"])


class FakeHttp:
    def __init__(self, result): self.result, self.calls = result, []
    def get_json(self, path, params): self.calls.append((path, params)); return self.result


class McpFakeClient:
    def __init__(self, items, read_only=True): self.items, self.read_only, self.called = items, read_only, None
    async def __aenter__(self): return self
    async def __aexit__(self, *args): pass
    async def list_tools(self):
        return [type("Tool", (), {"name": "read_traces", "annotations": type("A", (), {"read_only_hint": self.read_only})()})()]
    async def call_tool(self, name, args):
        self.called = (name, args)
        return type("Result", (), {"is_error": False, "structured_content": {"items": self.items}})()


class ConnectorTests(unittest.TestCase):
    def _inline_async(self, function, *args):
        coroutine = function(*args)
        try:
            return coroutine.send(None)
        except StopIteration as completed:
            return completed.value

    def test_http_transport_rejects_non_loopback_plain_http(self):
        with self.assertRaises(ValueError): GetOnlyJsonClient("http://monitor.example")

    def test_http_transport_rejects_path_outside_fixed_allowlist(self):
        client = GetOnlyJsonClient("https://monitor.example", allowed_paths=frozenset({"api/v1/query_range"}))
        with self.assertRaisesRegex(Exception, "connector_path_not_allowlisted"):
            client.get_json("api/v1/admin", {})

    def test_prometheus_uses_fixed_range_get_and_returns_metrics(self):
        query = request()
        http = FakeHttp({"status": "success", "data": {"result": [{"values": [[query.start.timestamp(), "2"], [query.end.timestamp(), "4"]]}]}})
        result = PrometheusRangeConnector(http).execute(query)
        self.assertEqual(http.calls[0][0], "api/v1/query_range")
        self.assertEqual(result[0].source_type, "metrics")
        self.assertIn("latest=4", result[0].summary)

    def test_loki_redacts_secret_values_and_escapes_search(self):
        query = request(ReadOperation.LOGS_SEARCH)
        http = FakeHttp({"status": "success", "data": {"result": [{"values": [[str(int(query.end.timestamp() * 1e9)), "token=abc123 timeout"]]}]}})
        result = LokiRangeConnector(http).execute(query)
        self.assertIn("[REDACTED]", result[0].summary)
        self.assertNotIn("abc123", result[0].summary)
        self.assertIn("timeout", http.calls[0][1]["query"])

    def test_mcp_calls_only_fixed_read_only_tool(self):
        query = request(ReadOperation.TRACES_READ)
        item = EvidenceArtifact(source_type="traces", source_ref="trace:1", service=query.service, observed_at=query.end, summary="trace")
        client = McpFakeClient([item.model_dump(mode="json")])
        connector = McpReadConnector("https://mcp.example/mcp", ReadOperation.TRACES_READ, "read_traces", client_factory=lambda: client)
        with patch("app.connectors.mcp.anyio.run", side_effect=self._inline_async):
            self.assertEqual(connector.execute(query)[0].source_type, "traces")
        self.assertEqual(client.called[0], "read_traces")
        self.assertNotIn("hypothesis_ids", client.called[1])

    def test_mcp_requires_read_only_hint(self):
        query = request(ReadOperation.TRACES_READ)
        client = McpFakeClient([], read_only=False)
        connector = McpReadConnector("https://mcp.example/mcp", ReadOperation.TRACES_READ, "read_traces", client_factory=lambda: client)
        with patch("app.connectors.mcp.anyio.run", side_effect=self._inline_async):
            with self.assertRaisesRegex(Exception, "mcp_tool_not_declared_read_only"):
                connector.execute(query)

    def test_no_live_config_means_empty_registry(self):
        self.assertIsNone(create_configured_connector_registry(Settings()).get(ReadOperation.LOGS_SEARCH))

    def test_mock_connector_is_explicitly_marked_and_window_bounded(self):
        query = request()
        artifact = EvidenceArtifact(source_type="metrics", source_ref="mock://sample", service=query.service, observed_at=query.end, summary="fixture")
        connector = MockReadOnlyConnector(ReadOperation.METRICS_READ, [artifact])
        self.assertTrue(connector.is_mock)
        self.assertEqual(len(connector.execute(query)), 1)

    def test_sql_policy_caps_rows_and_rejects_unlisted_or_mutating_sql(self):
        policy = ReadOnlySqlPolicy(frozenset({"observability.events"}), max_rows=20)
        self.assertIn("LIMIT 20", policy.validate("SELECT * FROM observability.events"))
        self.assertIn("LIMIT 20", policy.validate("SELECT * FROM observability.events LIMIT 500"))
        for sql in (
            "DELETE FROM observability.events",
            "SELECT * FROM private.users",
            "SELECT * FROM observability.events; DELETE FROM observability.events",
            "SELECT pg_sleep(30) FROM observability.events",
            "SELECT * FROM observability.events FOR UPDATE",
        ):
            with self.subTest(sql=sql), self.assertRaises(Exception):
                policy.validate(sql)

    def test_sql_executor_refuses_non_postgresql_engine(self):
        from app.connectors.readonly_sql import ReadOnlySqlExecutor

        policy = ReadOnlySqlPolicy(frozenset({"events"}))
        with self.assertRaisesRegex(ValueError, "requires a PostgreSQL engine"):
            ReadOnlySqlExecutor(create_engine("sqlite+pysqlite:///:memory:"), policy)

    def test_api_role_grants_are_separate_and_operator_can_read(self):
        settings = Settings(api_read_token="r" * 40, api_ingest_token="i" * 40,
                            api_operator_token="o" * 40)
        request_context = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(settings=settings)),
                                          state=SimpleNamespace())
        self.assertEqual(require_api_role("read")(request_context, "Bearer " + "r" * 40), "read")
        with self.assertRaisesRegex(Exception, "Insufficient API role"):
            require_api_role("operator")(request_context, "Bearer " + "i" * 40)
        self.assertEqual(require_api_role("read")(request_context, "Bearer " + "o" * 40), "read")

    def test_api_role_fails_closed_when_not_configured(self):
        request_context = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(settings=Settings())),
                                          state=SimpleNamespace())
        with self.assertRaisesRegex(Exception, "API role is not configured"):
            require_api_role("read")(request_context, "Bearer " + "r" * 40)

    def test_production_requires_operator_token_and_tokens_must_be_distinct(self):
        with self.assertRaises(ValueError): Settings(app_env="production")
        with self.assertRaises(ValueError): Settings(app_env="production", api_operator_token="")
        with self.assertRaises(ValueError):
            Settings(api_read_token="same", api_ingest_token="same")
