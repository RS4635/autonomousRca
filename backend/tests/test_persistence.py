"""Database repository checks using SQLite as a local PostgreSQL substitute."""

import unittest
from datetime import datetime, timezone

from app.db.database import Database
from app.db.models import Base
from app.db.repository import SqlStore
from app.schemas.api import AlertCreate, InvestigationCreate


class SqlStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.database = Database("sqlite+pysqlite:///:memory:")
        Base.metadata.create_all(self.database.engine)
        self.store = SqlStore(self.database.session_factory)

    def tearDown(self) -> None:
        self.database.dispose()

    def make_alert(self) -> AlertCreate:
        return AlertCreate(
            source="Prometheus",
            external_id="db-alert-1",
            service="checkout-api",
            category="latency",
            severity="critical",
            occurred_at=datetime.now(timezone.utc),
            summary="p95 latency exceeded its threshold",
            payload={"metric": "http_request_duration_seconds"},
        )

    def test_alerts_persist_and_deduplicate_case_insensitive_source(self) -> None:
        first, created = self.store.create_alert(self.make_alert())
        duplicate, duplicate_created = self.store.create_alert(self.make_alert())

        self.assertTrue(created)
        self.assertFalse(duplicate_created)
        self.assertEqual(first.id, duplicate.id)
        self.assertEqual(first.source, "prometheus")
        self.assertEqual(self.store.get_alert(first.id).id, first.id)
        self.assertEqual(len(self.store.list_alerts(limit=10, offset=0)), 1)

    def test_investigation_and_empty_evidence_state_persist(self) -> None:
        alert, _ = self.store.create_alert(self.make_alert())
        investigation = self.store.create_investigation(
            InvestigationCreate(alert_id=alert.id, time_window_seconds=900, max_tool_calls=10)
        )

        restored = self.store.get_investigation(investigation.id)
        self.assertEqual(restored.status, "queued")
        self.assertEqual(restored.tool_call_count, 0)
        self.assertEqual(restored.max_tool_calls, 10)
        self.assertEqual(self.store.get_evidence(investigation.id), [])
        self.assertIsNone(self.store.get_report(investigation.id))
        self.assertEqual(len(self.store.list_investigations(limit=10, offset=0)), 1)

    def test_database_health_check_executes_read_only_select(self) -> None:
        self.database.check()

if __name__ == "__main__":
    unittest.main()
