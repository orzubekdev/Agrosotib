import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Enum, ForeignKey, Index, Numeric
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.models.base import Base, UUIDMixin
from app.models.enums import StockReservationStatus


class StockReservation(UUIDMixin, Base):
    """AVAILABLE -> RESERVED -> SOLD/RELEASED (Phase 12 spec §36-38). Created
    once per order item at checkout time, at the same moment the item's
    quantity is decremented from `Product.available_quantity` — this row is
    the record of *why* that quantity is gone and what should happen to it
    if payment never completes."""

    __tablename__ = "stock_reservations"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="stock_reservation_quantity_positive"),
        Index("ix_stock_reservations_status_expires", "status", "expires_at"),
    )

    product_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("products.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    order_item_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("order_items.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    quantity: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    status: Mapped[StockReservationStatus] = mapped_column(
        Enum(StockReservationStatus, name="stock_reservation_status"),
        nullable=False,
        default=StockReservationStatus.RESERVED,
        index=True,
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    product: Mapped["Product"] = relationship()
    order_item: Mapped["OrderItem"] = relationship()
