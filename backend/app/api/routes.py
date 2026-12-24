"""Versioned HTTP endpoints for alerts and investigations."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status

from app.api.dependencies import get_store
from app.api.security import require_api_role
from app.db.repository import RcaStore
from app.schemas.api import (
    AlertCreate,
    AlertRead,
    EvidenceRead,
    InvestigationCreate,
    InvestigationRead,
    RcaReportRead,
)

router = APIRouter(prefix="/api/v1")
StoreDep = Annotated[RcaStore, Depends(get_store)]


@router.post("/alerts", response_model=AlertRead, status_code=status.HTTP_201_CREATED,
             dependencies=[Depends(require_api_role("ingest"))])
def create_alert(request: AlertCreate, response: Response, store: StoreDep) -> AlertRead:
    alert, created = store.create_alert(request)
    if not created:
        response.status_code = status.HTTP_200_OK
    return alert


@router.get("/alerts", response_model=list[AlertRead],
            dependencies=[Depends(require_api_role("read"))])
def list_alerts(
    store: StoreDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[AlertRead]:
    return store.list_alerts(limit=limit, offset=offset)


@router.get("/alerts/{alert_id}", response_model=AlertRead,
            dependencies=[Depends(require_api_role("read"))])
def get_alert(alert_id: UUID, store: StoreDep) -> AlertRead:
    alert = store.get_alert(alert_id)
    if alert is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alert not found")
    return alert


@router.post(
    "/investigations",
    response_model=InvestigationRead,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(require_api_role("operator"))],
)
def create_investigation(request: InvestigationCreate, store: StoreDep) -> InvestigationRead:
    if store.get_alert(request.alert_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alert not found")
    return store.create_investigation(request)


@router.get("/investigations", response_model=list[InvestigationRead],
            dependencies=[Depends(require_api_role("read"))])
def list_investigations(
    store: StoreDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[InvestigationRead]:
    return store.list_investigations(limit=limit, offset=offset)


@router.get("/investigations/{investigation_id}", response_model=InvestigationRead,
            dependencies=[Depends(require_api_role("read"))])
def get_investigation(investigation_id: UUID, store: StoreDep) -> InvestigationRead:
    investigation = store.get_investigation(investigation_id)
    if investigation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Investigation not found")
    return investigation


@router.get("/investigations/{investigation_id}/evidence", response_model=list[EvidenceRead],
            dependencies=[Depends(require_api_role("read"))])
def get_evidence(investigation_id: UUID, store: StoreDep) -> list[EvidenceRead]:
    evidence = store.get_evidence(investigation_id)
    if evidence is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Investigation not found")
    return evidence


@router.get("/investigations/{investigation_id}/report", response_model=RcaReportRead,
            dependencies=[Depends(require_api_role("read"))])
def get_report(investigation_id: UUID, store: StoreDep) -> RcaReportRead:
    if store.get_investigation(investigation_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Investigation not found")
    report = store.get_report(investigation_id)
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not available")
    return report
