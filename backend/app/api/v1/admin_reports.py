"""Financial report + CSV/XLSX export (Phase 11 spec §28, §59-60)."""

import uuid
from datetime import date, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import AdminPrincipal, require_admin_principal
from app.jobs.tasks import report_export_job
from app.models.report_export import ReportExport
from app.repositories.report_export_repository import ReportExportRepository
from app.schemas.pagination import Page
from app.schemas.report import FinancialReportRead, ReportExportCreate, ReportExportRead
from app.services.report_service import ReportService

router = APIRouter(prefix="/admin/reports", tags=["admin"])

_require_reports = require_admin_principal("reports.read")
_require_export = require_admin_principal("export.run")


def get_report_service(db: Session = Depends(get_db)) -> ReportService:
    return ReportService(db)


@router.get("/finance", response_model=FinancialReportRead, summary="Financial report")
def finance_report(
    date_from: date | None = None,
    date_to: date | None = None,
    _principal: AdminPrincipal = Depends(_require_reports),
    service: ReportService = Depends(get_report_service),
) -> FinancialReportRead:
    today = date.today()
    return service.financial_report(date_from or (today - timedelta(days=30)), date_to or today)


@router.post(
    "/export",
    response_model=ReportExportRead,
    status_code=202,
    summary="Request a CSV/XLSX export — generated in the background (spec §60)",
)
def request_export(
    payload: ReportExportCreate,
    principal: AdminPrincipal = Depends(_require_export),
    db: Session = Depends(get_db),
) -> ReportExportRead:
    export = ReportExport(
        admin_id=principal.admin_user.id if principal.admin_user else None,
        performed_by_user_id=principal.user.id,
        report_type=payload.report_type,
        format=payload.format,
        filters={"date_from": payload.date_from, "date_to": payload.date_to},
    )
    db.add(export)
    db.commit()
    report_export_job.delay(str(export.id))
    return ReportExportRead.model_validate(export)


@router.get("/export", response_model=Page[ReportExportRead], summary="My export requests")
def list_exports(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    principal: AdminPrincipal = Depends(_require_export),
    db: Session = Depends(get_db),
) -> Page[ReportExportRead]:
    admin_id = principal.admin_user.id if principal.admin_user else None
    items, total = ReportExportRepository(db).list_paginated(
        admin_id=admin_id, page=page, page_size=page_size
    )
    return Page.of(
        [ReportExportRead.model_validate(e) for e in items],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.get(
    "/export/{export_id}",
    response_model=ReportExportRead,
    summary="Check an export's status",
    responses={404: {"description": "REPORT_EXPORT_NOT_FOUND"}},
)
def get_export(
    export_id: uuid.UUID,
    _principal: AdminPrincipal = Depends(_require_export),
    service: ReportService = Depends(get_report_service),
) -> ReportExportRead:
    return ReportExportRead.model_validate(service.get(export_id))
