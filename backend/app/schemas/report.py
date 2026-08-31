import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.models.enums import ExportFormat, ExportStatus
from app.schemas.base import ORMBase


class FinancialReportRead(BaseModel):
    """Spec §28."""

    date_from: str
    date_to: str
    gmv: float
    revenue: float
    commission: float
    delivery_revenue: float
    farmer_earnings: float
    driver_earnings: float
    refunds: float
    payouts: float


REPORT_TYPES = (
    "orders",
    "payments",
    "transactions",
    "payouts",
    "deliveries",
    "users",
    # Phase 15 spec §66 — aggregate/summary report types, not raw row dumps.
    "sales_report",
    "delivery_report",
    "driver_report",
    "farmer_report",
    "financial_report",
    "region_report",
)


class ReportExportCreate(BaseModel):
    report_type: str = Field(..., description=f"One of: {', '.join(REPORT_TYPES)}")
    format: ExportFormat
    date_from: str | None = None
    date_to: str | None = None


class ReportExportRead(ORMBase):
    id: uuid.UUID
    report_type: str
    format: ExportFormat
    status: ExportStatus
    file_url: str | None
    error: str | None
    created_at: datetime
    completed_at: datetime | None
