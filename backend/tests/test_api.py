"""Contract checks for API schemas, route handlers, and OpenAPI registration."""

import unittest
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import HTTPException, Response
from pydantic import ValidationError

from app.api.routes import (
    create_alert,
    create_investigation,
    get_alert,
    get_evidence,
    get_investigation,
    get_report,
    list_alerts,
)
from app.db.memory_store import MemoryStore
from app.main import create_app
from app.schemas.api import AlertCreate, InvestigationCreate


class ApiContractTests(unittest.TestCase):
    def setUp(self) -> None:
        self.store = MemoryStore()

    @staticmethod
    def alert_body(**overrides: object) -> dict[str, object]:
        body: dict[str, object] = {
            "source": "prometheus",
            "external_id": "alert-123",
            "service": "checkout-api",
            "category": "latency",
            "severity": "critical",
            "occurred_at": datetime.now(timezone.utc).isoformat(),
            "summary": "p95 latency exceeded the service threshold",
            "payload": {"metric": "http_request_duration_seconds"},
        }
        body.update(overrides)
        return body

    def test_alert_creation_is_idempotent_and_listable(self) -> None:
        request = AlertCreate.model_validate(self.alert_body())
        first = create_alert(request, Response(), self.store)
        duplicate_response = Response()
        duplicate = create_alert(request, duplicate_response, self.store)

        self.assertEqual(first.id, duplicate.id)
        self.assertEqual(duplicate_response.status_code, 200)
        self.assertEqual([alert.id for alert in list_alerts(self.store)], [first.id])
        self.assertEqual(get_alert(first.id, self.store).id, first.id)

    def test_alert_schema_requires_timezone_and_bounds_payload(self) -> None:
        with self.assertRaises(ValidationError):
            AlertCreate.model_validate(self.alert_body(occurred_at="2026-12-24T10:30:00"))
        with self.assertRaises(ValidationError):
            AlertCreate.model_validate(self.alert_body(payload={"blob": "x" * 17_000}))

    def test_investigation_is_queued_and_call_budget_is_capped(self) -> None:
        alert = create_alert(AlertCreate.model_validate(self.alert_body()), Response(), self.store)
        investigation_request = InvestigationCreate(alert_id=alert.id, max_tool_calls=10)
        investigation = create_investigation(investigation_request, self.store)

        self.assertEqual(investigation.status, "queued")
        self.assertEqual(investigation.tool_call_count, 0)
        with self.assertRaises(ValidationError):
            InvestigationCreate(alert_id=alert.id, max_tool_calls=11)

    def test_missing_records_raise_not_found(self) -> None:
        missing_id = uuid4()
        for handler in (get_alert, get_investigation):
            with self.assertRaises(HTTPException) as raised:
                handler(missing_id, self.store)
            self.assertEqual(raised.exception.status_code, 404)

        for handler in (get_evidence, get_report):
            with self.assertRaises(HTTPException) as raised:
                handler(missing_id, self.store)
            self.assertEqual(raised.exception.status_code, 404)

    def test_openapi_registers_expected_endpoints(self) -> None:
        schema = create_app().openapi()
        paths = schema["paths"]
        self.assertIn("/api/v1/alerts", paths)
        self.assertIn("/api/v1/investigations/{investigation_id}/evidence", paths)
        self.assertIn("/api/v1/investigations/{investigation_id}/report", paths)
        self.assertIn("/health/ready", paths)
        protected_operations = (
            ("/api/v1/alerts", "get"),
            ("/api/v1/alerts", "post"),
            ("/api/v1/alerts/{alert_id}", "get"),
            ("/api/v1/investigations", "get"),
            ("/api/v1/investigations", "post"),
            ("/api/v1/investigations/{investigation_id}", "get"),
            ("/api/v1/investigations/{investigation_id}/evidence", "get"),
            ("/api/v1/investigations/{investigation_id}/report", "get"),
        )
        for path, method in protected_operations:
            with self.subTest(path=path, method=method):
                parameters = paths[path][method].get("parameters", [])
                self.assertTrue(any(item["in"] == "header" and item["name"] == "authorization" for item in parameters))
        self.assertNotIn("parameters", paths["/health/ready"]["get"])



if __name__ == "__main__":
    unittest.main()
