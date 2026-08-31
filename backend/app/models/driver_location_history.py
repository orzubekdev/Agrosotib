import uuid
from datetime import datetime

from geoalchemy2 import Geography
from sqlalchemy import DateTime, ForeignKey, Index, Numeric
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, UUIDMixin


class DriverLocationHistory(UUIDMixin, Base):
    """Per-delivery location breadcrumb (Phase 9 spec §15-19) — distinct from
    Phase 8's `driver_locations` (a driver-wide breadcrumb with no delivery
    context, used for the matching/idle-time score). This table ties a fix to
    the specific delivery it happened during, which is what buyer replay/ETA
    history and analytics aggregation actually need. Pruned by
    `LOCATION_HISTORY_RETENTION_DAYS` (spec §19)."""

    __tablename__ = "driver_location_history"
    __table_args__ = (
        Index("ix_driver_location_history_driver_recorded", "driver_id", "recorded_at"),
        Index("ix_driver_location_history_delivery_recorded", "delivery_id", "recorded_at"),
    )

    driver_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("driver_profiles.id", ondelete="CASCADE"), nullable=False
    )
    delivery_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("delivery_requests.id", ondelete="SET NULL")
    )
    location: Mapped[str] = mapped_column(
        Geography(geometry_type="POINT", srid=4326), nullable=False
    )
    latitude: Mapped[float] = mapped_column(Numeric(9, 6), nullable=False)
    longitude: Mapped[float] = mapped_column(Numeric(9, 6), nullable=False)
    speed: Mapped[float | None] = mapped_column(Numeric(6, 2))
    heading: Mapped[float | None] = mapped_column(Numeric(5, 2))
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )

    driver: Mapped["DriverProfile"] = relationship()
    delivery: Mapped["DeliveryRequest | None"] = relationship()
