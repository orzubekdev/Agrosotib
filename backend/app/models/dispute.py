import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDMixin
from app.models.enums import DisputeReason, DisputeResolutionAction, DisputeStatus


class Dispute(UUIDMixin, TimestampMixin, Base):
    """Spec §57-61 — buyer-initiated payment dispute, distinct from the
    existing `Complaint` (Phase 13, delivery-service-quality complaints)
    and `Refund` (a buyer-requested, admin-approved money-back flow that
    doesn't gate a farmer's escrowed earning). Opening a dispute calls
    `EscrowService.open_dispute_hold()`, freezing the order's escrow
    release until an admin resolves it."""

    __tablename__ = "disputes"

    order_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("orders.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    payment_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("payments.id", ondelete="SET NULL")
    )
    opened_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    reason: Mapped[DisputeReason] = mapped_column(
        Enum(DisputeReason, name="dispute_reason"), nullable=False
    )
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[DisputeStatus] = mapped_column(
        Enum(DisputeStatus, name="dispute_status"),
        nullable=False,
        default=DisputeStatus.OPEN,
        index=True,
    )
    resolution_action: Mapped[DisputeResolutionAction | None] = mapped_column(
        Enum(DisputeResolutionAction, name="dispute_resolution_action")
    )
    resolution_note: Mapped[str | None] = mapped_column(Text)
    resolved_by_admin_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    order: Mapped["Order"] = relationship()
    payment: Mapped["Payment | None"] = relationship()
    opened_by: Mapped["User"] = relationship()
