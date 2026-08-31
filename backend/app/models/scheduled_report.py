"""Admin-configured recurring reports (spec §71-72) — the exact idempotent-
sweep pattern `Announcement.send_due()` established in Phase 14: a Celery
beat job polls for due rows (`next_run_at <= now()`), generates + delivers,
then advances `next_run_at` by the configured frequency so the same
schedule is never double-fired on a re-run."""

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, String
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDMixin
from app.models.enums import ExportFormat, ReportFrequency


class ScheduledReport(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "scheduled_reports"

    # References `users.id`, not `admin_users.id` — same
    # `require_permission()`-resolves-to-a-User convention as
    # `AdminAction.admin_user_id` (Phase 11), since this table's own API
    # router is `require_permission`-gated like the rest of `/admin/
    # analytics`, not `AdminPrincipal`-gated like `/admin/reports`.
    admin_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    # SALES_REPORT/DELIVERY_REPORT/DRIVER_REPORT/FARMER_REPORT/
    # FINANCIAL_REPORT/REGION_REPORT (spec §66) — free string, same
    # dispatch-by-string convention as `ReportExport.report_type`.
    report_type: Mapped[str] = mapped_column(String(50), nullable=False)
    format: Mapped[ExportFormat] = mapped_column(
        Enum(ExportFormat, name="export_format", create_type=False), nullable=False
    )
    frequency: Mapped[ReportFrequency] = mapped_column(
        Enum(ReportFrequency, name="report_frequency"), nullable=False
    )
    filters: Mapped[dict | None] = mapped_column(JSONB)
    # Delivery is always "land in the admin dashboard export list" (spec
    # §72's DASHBOARD option) — EMAIL delivery reuses the existing mock
    # EmailProvider (Phase 14) when `deliver_email` is set, consistent
    # with every other email touchpoint in this codebase still being mock.
    deliver_email: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    next_run_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
