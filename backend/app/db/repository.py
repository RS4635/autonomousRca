"""PostgreSQL repository for application-owned alerts and investigations."""

from datetime import timedelta, timezone
from typing import Protocol
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.db.models import AlertRecord, EvidenceRecord, InvestigationRecord, RcaReportRecord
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


class RcaStore(Protocol):
    def create_alert(self, request: AlertCreate) -> tuple[AlertRead, bool]: ...
    def get_alert(self, alert_id: UUID) -> AlertRead | None: ...
    def list_alerts(self, limit: int, offset: int) -> list[AlertRead]: ...
    def create_investigation(self, request: InvestigationCreate) -> InvestigationRead: ...
    def get_investigation(self, investigation_id: UUID) -> InvestigationRead | None: ...
    def list_investigations(self, limit: int, offset: int) -> list[InvestigationRead]: ...
    def get_evidence(self, investigation_id: UUID) -> list[EvidenceRead] | None: ...
    def get_report(self, investigation_id: UUID) -> RcaReportRead | None: ...


class SqlStore:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self.session_factory = session_factory

    def create_alert(self, request: AlertCreate) -> tuple[AlertRead, bool]:
        normalized_source = request.source.casefold()
        with self.session_factory() as session:
            existing = session.scalar(
                select(AlertRecord).where(
                    AlertRecord.source == normalized_source,
                    AlertRecord.external_id == request.external_id,
                )
            )
            if existing is not None:
                return AlertRead.model_validate(existing), False

            alert = AlertRecord(
                **request.model_dump(exclude={"source"}),
                source=normalized_source,
                status=AlertStatus.RECEIVED.value,
            )
            session.add(alert)
            try:
                session.commit()
            except IntegrityError:
                session.rollback()
                existing = session.scalar(
                    select(AlertRecord).where(
                        AlertRecord.source == normalized_source,
                        AlertRecord.external_id == request.external_id,
                    )
                )
                if existing is None:
                    raise
                return AlertRead.model_validate(existing), False
            session.refresh(alert)
            return AlertRead.model_validate(alert), True

    def get_alert(self, alert_id: UUID) -> AlertRead | None:
        with self.session_factory() as session:
            alert = session.get(AlertRecord, alert_id)
            return AlertRead.model_validate(alert) if alert is not None else None

    def list_alerts(self, limit: int, offset: int) -> list[AlertRead]:
        with self.session_factory() as session:
            records = session.scalars(
                select(AlertRecord).order_by(AlertRecord.received_at.desc()).limit(limit).offset(offset)
            )
            return [AlertRead.model_validate(record) for record in records]

    def create_investigation(self, request: InvestigationCreate) -> InvestigationRead:
        with self.session_factory() as session:
            alert = session.get(AlertRecord, request.alert_id)
            if alert is None:
                raise LookupError("Alert not found")
            time_end = alert.occurred_at
            if time_end.tzinfo is None:
                time_end = time_end.replace(tzinfo=timezone.utc)
            investigation = InvestigationRecord(
                alert_id=request.alert_id,
                status=InvestigationStatus.QUEUED.value,
                time_window_start=time_end - timedelta(seconds=request.time_window_seconds),
                time_window_end=time_end,
                max_tool_calls=request.max_tool_calls,
                tool_call_count=0,
            )
            session.add(investigation)
            session.commit()
            session.refresh(investigation)
            return InvestigationRead.model_validate(investigation)

    def get_investigation(self, investigation_id: UUID) -> InvestigationRead | None:
        with self.session_factory() as session:
            item = session.get(InvestigationRecord, investigation_id)
            return InvestigationRead.model_validate(item) if item is not None else None

    def list_investigations(self, limit: int, offset: int) -> list[InvestigationRead]:
        with self.session_factory() as session:
            records = session.scalars(
                select(InvestigationRecord)
                .order_by(InvestigationRecord.created_at.desc())
                .limit(limit)
                .offset(offset)
            )
            return [InvestigationRead.model_validate(record) for record in records]

    def get_evidence(self, investigation_id: UUID) -> list[EvidenceRead] | None:
        with self.session_factory() as session:
            if session.get(InvestigationRecord, investigation_id) is None:
                return None
            records = session.scalars(
                select(EvidenceRecord)
                .where(EvidenceRecord.investigation_id == investigation_id)
                .order_by(EvidenceRecord.observed_at.asc())
            )
            return [EvidenceRead.model_validate(record) for record in records]

    def get_report(self, investigation_id: UUID) -> RcaReportRead | None:
        with self.session_factory() as session:
            report = session.scalar(
                select(RcaReportRecord).where(RcaReportRecord.investigation_id == investigation_id)
            )
            if report is None:
                return None
            evidence = session.scalars(
                select(EvidenceRecord).where(EvidenceRecord.investigation_id == investigation_id)
            )
            return RcaReportRead(
                investigation_id=report.investigation_id,
                outcome=report.outcome,
                root_cause_summary=report.root_cause_summary,
                confidence=report.confidence,
                supporting_evidence=[EvidenceRead.model_validate(item) for item in evidence],
            )
