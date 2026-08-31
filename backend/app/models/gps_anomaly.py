"""Basic GPS spoofing/anomaly flags (spec §79-80) — heuristic, no ML.
Written by `LocationService.record()` alongside the normal location write,
never blocks the update itself (a flagged ping is still recorded — this is
an admin-visibility signal, not an enforcement mechanism)."""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, Numeric, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.models.base import Base, UUIDMixin
from app.models.enums import GpsAnomalyType


class GpsAnomaly(Base, UUIDMixin):
    __tablename__ = "gps_anomalies"

    driver_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("driver_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    anomaly_type: Mapped[GpsAnomalyType] = mapped_column(
        Enum(GpsAnomalyType, name="gps_anomaly_type"), nullable=False
    )
    # e.g. implied speed in km/h for IMPOSSIBLE_SPEED — kept as a plain
    # number, the specific meaning depends on anomaly_type (documented at
    # the one call site that writes it, GpsAnomalyDetector).
    detail_value: Mapped[float | None] = mapped_column(Numeric(10, 2))
    details: Mapped[str | None] = mapped_column(Text)
    detected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )
