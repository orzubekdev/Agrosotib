import uuid

from geoalchemy2 import Geography
from sqlalchemy import Boolean, ForeignKey, Index, Numeric, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDMixin


class Address(UUIDMixin, TimestampMixin, Base):
    """Universal address table — used by users, farms, and order pickup/delivery
    points."""

    __tablename__ = "addresses"
    __table_args__ = (Index("ix_addresses_location", "location", postgresql_using="gist"),)

    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str | None] = mapped_column(String(100))
    address_line: Mapped[str] = mapped_column(Text, nullable=False)
    city: Mapped[str | None] = mapped_column(String(100))
    district: Mapped[str | None] = mapped_column(String(100))
    # Best-effort text-match resolution against `Region.name`/`aliases`
    # (Phase 15, `RegionResolver`) — nullable, never blocks address
    # creation if nothing matches (see `region.py` module docstring).
    region_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("regions.id", ondelete="SET NULL"), index=True
    )
    latitude: Mapped[float] = mapped_column(Numeric(9, 6), nullable=False)
    longitude: Mapped[float] = mapped_column(Numeric(9, 6), nullable=False)
    location: Mapped[str] = mapped_column(
        Geography(geometry_type="POINT", srid=4326), nullable=False
    )
    # Only meaningful for a user's own saved addresses (buyer checkout default
    # etc.) — AddressService enforces "at most one default per user".
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    user: Mapped["User | None"] = relationship(back_populates="addresses")
