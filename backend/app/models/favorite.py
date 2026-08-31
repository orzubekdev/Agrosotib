import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.models.base import Base, UUIDMixin


class Favorite(UUIDMixin, Base):
    __tablename__ = "favorites"
    __table_args__ = (
        CheckConstraint(
            "(product_id IS NOT NULL AND farmer_id IS NULL) "
            "OR (product_id IS NULL AND farmer_id IS NOT NULL)",
            name="exactly_one_target",
        ),
        Index(
            "uq_favorites_buyer_product",
            "buyer_id",
            "product_id",
            unique=True,
            postgresql_where="product_id IS NOT NULL",
        ),
        Index(
            "uq_favorites_buyer_farmer",
            "buyer_id",
            "farmer_id",
            unique=True,
            postgresql_where="farmer_id IS NOT NULL",
        ),
    )

    buyer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("buyer_profiles.id", ondelete="CASCADE"), nullable=False
    )
    product_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("products.id", ondelete="CASCADE")
    )
    farmer_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("farmer_profiles.id", ondelete="CASCADE")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    buyer: Mapped["BuyerProfile"] = relationship(back_populates="favorites")
    product: Mapped["Product | None"] = relationship()
    farmer: Mapped["FarmerProfile | None"] = relationship()
