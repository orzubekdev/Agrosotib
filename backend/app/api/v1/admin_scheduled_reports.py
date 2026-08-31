"""Recurring reports (spec §71-72)."""

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_permission
from app.models.user import User
from app.schemas.scheduled_report import ScheduledReportCreate, ScheduledReportRead
from app.services.scheduled_report_service import ScheduledReportService

router = APIRouter(prefix="/admin/scheduled-reports", tags=["admin"])

_require_export = require_permission("analytics.export")


def get_service(db: Session = Depends(get_db)) -> ScheduledReportService:
    return ScheduledReportService(db)


@router.post(
    "", response_model=ScheduledReportRead, status_code=201, summary="Schedule a recurring report"
)
def create(
    payload: ScheduledReportCreate,
    admin: User = Depends(_require_export),
    service: ScheduledReportService = Depends(get_service),
) -> ScheduledReportRead:
    schedule = service.create(
        admin.id,
        report_type=payload.report_type,
        format=payload.format,
        frequency=payload.frequency,
        filters={"date_from": payload.date_from, "date_to": payload.date_to},
        deliver_email=payload.deliver_email,
    )
    return ScheduledReportRead.model_validate(schedule)


@router.get("", response_model=list[ScheduledReportRead], summary="My scheduled reports")
def list_mine(
    admin: User = Depends(_require_export),
    service: ScheduledReportService = Depends(get_service),
) -> list[ScheduledReportRead]:
    return [ScheduledReportRead.model_validate(s) for s in service.list_for_admin(admin.id)]


@router.delete(
    "/{schedule_id}",
    response_model=ScheduledReportRead,
    summary="Deactivate a scheduled report",
    responses={404: {"description": "SCHEDULED_REPORT_NOT_FOUND"}},
)
def deactivate(
    schedule_id: uuid.UUID,
    admin: User = Depends(_require_export),
    service: ScheduledReportService = Depends(get_service),
) -> ScheduledReportRead:
    schedule = service.deactivate(admin.id, schedule_id)
    return ScheduledReportRead.model_validate(schedule)
