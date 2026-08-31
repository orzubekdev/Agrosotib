import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDMixin
from app.models.enums import DataRequestStatus, DataRequestType


class DataRequest(UUIDMixin, TimestampMixin, Base):
    """Spec §106-107 — a user's own request to export their data or delete
    their account. Deliberately a *request*, not an immediate action:
    export is processed synchronously today (small enough dataset per
    user not to need a queue — see `DataRequestService.process_export`),
    but deletion always stays PENDING for admin review, since financial/
    legal records (payments, ledger entries, tax-relevant history) may
    need to survive under retention rules the requester can't waive
    themselves — this table is the audit trail proving the request was
    made and reviewed, not a trigger for an unreviewed hard delete.
    """

    __tablename__ = "data_requests"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    type: Mapped[DataRequestType] = mapped_column(
        Enum(DataRequestType, name="data_request_type"), nullable=False
    )
    status: Mapped[DataRequestStatus] = mapped_column(
        Enum(DataRequestStatus, name="data_request_status"),
        nullable=False,
        default=DataRequestStatus.PENDING,
        index=True,
    )
    note: Mapped[str | None] = mapped_column(Text)
    export_file_path: Mapped[str | None] = mapped_column(String(500))
    processed_by_admin_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped["User"] = relationship()
