import uuid

from sqlalchemy import Enum, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDMixin
from app.models.enums import ComplaintCategory, ComplaintStatus


class Complaint(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "complaints"

    order_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("orders.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    against_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )
    # Nullable — pre-Phase-13 rows (if any) predate typed categories; the new
    # buyer-facing driver-complaint endpoint always sets one (Phase 13 §57).
    category: Mapped[ComplaintCategory | None] = mapped_column(
        Enum(ComplaintCategory, name="complaint_category")
    )
    reason: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[ComplaintStatus] = mapped_column(
        Enum(ComplaintStatus, name="complaint_status"),
        nullable=False,
        default=ComplaintStatus.OPEN,
        index=True,
    )
    admin_note: Mapped[str | None] = mapped_column(Text)

    order: Mapped["Order"] = relationship()
    created_by: Mapped["User"] = relationship(foreign_keys=[created_by_user_id])
    against: Mapped["User | None"] = relationship(foreign_keys=[against_user_id])
