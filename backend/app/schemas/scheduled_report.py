import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import ExportFormat, ReportFrequency
from app.schemas.report import REPORT_TYPES


class ScheduledReportCreate(BaseModel):
    report_type: str = Field(..., description=f"One of: {', '.join(REPORT_TYPES)}")
    format: ExportFormat
    frequency: ReportFrequency
    date_from: str | None = None
    date_to: str | None = None
    deliver_email: bool = False


class ScheduledReportRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    report_type: str
    format: ExportFormat
    frequency: ReportFrequency
    deliver_email: bool
    next_run_at: datetime
    last_run_at: datetime | None
    is_active: bool
    created_at: datetime
