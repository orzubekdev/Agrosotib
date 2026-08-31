"""Wholesale quantity-based pricing (spec §8-10) — an optional, more
specific override on top of `Product.price` (the flat/retail-ish default,
also what a quantity below every tier's min_quantity still pays). Mirrors
Phase 16's `PricingRule` shape: a small, explicit table an admin/farmer
populates, with the base column staying the honest no-configuration
fallback rather than an invented example row."""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Numeric
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.models.base import Base, UUIDMixin


class ProductPriceTier(UUIDMixin, Base):
    __tablename__ = "product_price_tiers"

    product_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    min_quantity: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    # NULL = open-ended ("500+ kg").
    max_quantity: Mapped[float | None] = mapped_column(Numeric(10, 2))
    price_per_unit: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    product: Mapped["Product"] = relationship(back_populates="price_tiers")
