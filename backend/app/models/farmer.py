import uuid

from geoalchemy2 import Geography
from sqlalchemy import Boolean, CheckConstraint, Enum, ForeignKey, Index, Numeric, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDMixin
from app.models.enums import FarmerStatus, VerificationStatus


class SellerProfile(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "seller_profiles"
    __table_args__ = (CheckConstraint("rating >= 0 AND rating <= 5", name="rating_range"),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    business_name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    rating: Mapped[float] = mapped_column(Numeric(3, 2), nullable=False, default=0)
    total_sales: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False, default=0)
    verification_status: Mapped[VerificationStatus] = mapped_column(
        Enum(VerificationStatus, name="verification_status"),
        nullable=False,
        default=VerificationStatus.PENDING,
        index=True,
    )
    # ACTIVE/SUSPENDED — independent of verification: an admin can suspend an
    # already-APPROVED farmer (e.g. for a policy violation) without having to
    # re-run verification. See require_approved_seller() in core/dependencies.py.
    status: Mapped[FarmerStatus] = mapped_column(
        Enum(FarmerStatus, name="farmer_status"),
        nullable=False,
        default=FarmerStatus.ACTIVE,
        index=True,
    )

    user: Mapped["User"] = relationship(back_populates="seller_profile")
    farms: Mapped[list["Farm"]] = relationship(
        back_populates="seller", cascade="all, delete-orphan", passive_deletes=True
    )
    products: Mapped[list["Product"]] = relationship(
        back_populates="farmer", foreign_keys="Product.farmer_id"
    )


class Farm(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "farms"
    __table_args__ = (Index("ix_farms_location", "location", postgresql_using="gist"),)

    # Column stays farmer_id (Phase 23: the FK target table was renamed to
    # seller_profiles, but this column name itself is deliberately not
    # migrated in this phase — see docs/PHASE_23_FARMER_TO_SELLER.md).
    farmer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("seller_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    address_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("addresses.id", ondelete="SET NULL")
    )
    area_hectare: Mapped[float | None] = mapped_column(Numeric(10, 2))
    location: Mapped[str | None] = mapped_column(Geography(geometry_type="POINT", srid=4326))
    # Mirrors `location` in plain columns purely so the API can serialize
    # lat/lng without a PostGIS round-trip (ST_X/ST_Y) on every read —
    # `location` remains the source of truth for any geo query (ST_DWithin, etc).
    latitude: Mapped[float | None] = mapped_column(Numeric(9, 6))
    longitude: Mapped[float | None] = mapped_column(Numeric(9, 6))
    # Soft-delete: a farm with products attached is never hard-deleted (would
    # orphan order history) — DELETE just flips this instead. See FarmService.
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    seller: Mapped["SellerProfile"] = relationship(back_populates="farms")
    address: Mapped["Address | None"] = relationship()
    products: Mapped[list["Product"]] = relationship(back_populates="farm")
