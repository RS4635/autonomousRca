"""Temporary in-process application store, replaced by PostgreSQL in Phase 5."""

from datetime import datetime, timedelta, timezone
from threading import RLock
from uuid import UUID, uuid4

from app.schemas.api import (
    AlertCreate,
    AlertRead,
    AlertStatus,
    EvidenceRead,
    InvestigationCreate,
    InvestigationRead,
    InvestigationStatus,
    RcaReportRead,
)


class MemoryStore:
    """Thread-safe process-local store used only until the persistence phase."""

    def __init__(self) -> None:
        self._lock = RLock()
        self._alerts: dict[UUID, AlertRead] = {}
        self._alert_keys: dict[tuple[str, str], UUID] = {}
        self._investigations: dict[UUID, InvestigationRead] = {}
        self._reports: dict[UUID, RcaReportRead] = {}
        self._evidence: dict[UUID, list[EvidenceRead]] = {}

    def create_alert(self, request: AlertCreate) -> tuple[AlertRead, bool]:
        key = (request.source.casefold(), request.external_id)
        with self._lock:
            existing_id = self._alert_keys.get(key)
            if existing_id is not None:
                return self._alerts[existing_id], False

            alert = AlertRead(
                id=uuid4(),
                **request.model_dump(),
                status=AlertStatus.RECEIVED,
                received_at=datetime.now(timezone.utc),
            )
            self._alerts[alert.id] = alert
            self._alert_keys[key] = alert.id
            return alert, True

    def get_alert(self, alert_id: UUID) -> AlertRead | None:
        with self._lock:
            return self._alerts.get(alert_id)

    def list_alerts(self, limit: int, offset: int) -> list[AlertRead]:
        with self._lock:
            ordered = sorted(self._alerts.values(), key=lambda item: item.received_at, reverse=True)
            return ordered[offset : offset + limit]

    def create_investigation(self, request: InvestigationCreate) -> InvestigationRead:
        with self._lock:
            alert = self._alerts[request.alert_id]
            end = alert.occurred_at
            investigation = InvestigationRead(
                id=uuid4(),
                alert_id=request.alert_id,
                status=InvestigationStatus.QUEUED,
                time_window_start=end - timedelta(seconds=request.time_window_seconds),
                time_window_end=end,
                max_tool_calls=request.max_tool_calls,
                tool_call_count=0,
                created_at=datetime.now(timezone.utc),
            )
            self._investigations[investigation.id] = investigation
            self._evidence[investigation.id] = []
            return investigation

    def get_investigation(self, investigation_id: UUID) -> InvestigationRead | None:
        with self._lock:
            return self._investigations.get(investigation_id)

    def list_investigations(self, limit: int, offset: int) -> list[InvestigationRead]:
        with self._lock:
            ordered = sorted(self._investigations.values(), key=lambda item: item.created_at, reverse=True)
            return ordered[offset : offset + limit]

    def get_evidence(self, investigation_id: UUID) -> list[EvidenceRead] | None:
        with self._lock:
            if investigation_id not in self._investigations:
                return None
            return list(self._evidence[investigation_id])

    def get_report(self, investigation_id: UUID) -> RcaReportRead | None:
        with self._lock:
            return self._reports.get(investigation_id)
