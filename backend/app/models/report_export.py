import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDMixin
from app.models.enums import ExportFormat, ExportStatus


class ReportExport(UUIDMixin, TimestampMixin, Base):
    """One CSV/XLSX export request (spec §59-60). Small exports could be
    generated synchronously, but every export in this phase goes through
    `jobs.report_export_job` uniformly — simpler than branching on size, and
    matches the spec's "large export: background job orqali" requirement
    without needing to define what counts as "large"."""

    __tablename__ = "report_exports"

    admin_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("admin_users.id", ondelete="SET NULL"), index=True
    )
    performed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    report_type: Mapped[str] = mapped_column(String(50), nullable=False)
    format: Mapped[ExportFormat] = mapped_column(
        Enum(ExportFormat, name="export_format"), nullable=False
    )
    status: Mapped[ExportStatus] = mapped_column(
        Enum(ExportStatus, name="export_status"), nullable=False, default=ExportStatus.PENDING
    )
    filters: Mapped[dict | None] = mapped_column(JSONB)
    file_url: Mapped[str | None] = mapped_column(Text)
    error: Mapped[str | None] = mapped_column(Text)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    admin: Mapped["AdminUser | None"] = relationship()
    performed_by_user: Mapped["User | None"] = relationship()
