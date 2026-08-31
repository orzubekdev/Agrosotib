import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.models.base import Base, UUIDMixin


class ProductStockAlert(UUIDMixin, Base):
    """ "Notify me" subscription for an out-of-stock product (Phase 12 spec
    §52-53). `notified_at` is set the moment the buyer is notified of a
    restock, and reset back to NULL if the product goes out of stock again —
    so one subscription correctly fires on every future restock, not just
    the first."""

    __tablename__ = "product_stock_alerts"
    __table_args__ = (
        UniqueConstraint("buyer_id", "product_id", name="uq_stock_alerts_buyer_product"),
    )

    buyer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("buyer_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    product_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    buyer: Mapped["BuyerProfile"] = relationship()
    product: Mapped["Product"] = relationship()
