"""Online/offline session tracking (spec §14) — a genuine gap before this
phase: `DriverService.set_status()` (Phase 8) only ever flipped
`DriverProfile.status`, no duration record was ever created. One open row
(`ended_at IS NULL`) at a time per driver; `DriverSessionService` closes it on
the next OFFLINE transition and computes `duration_seconds` then. This is
what makes "online hours" and true utilization (active delivery time / online
time, spec §15) possible instead of the coarse window-based approximation
`AnalyticsService` used before."""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.models.base import Base, UUIDMixin


class DriverSession(Base, UUIDMixin):
    __tablename__ = "driver_sessions"
    __table_args__ = (Index("ix_driver_sessions_driver_started", "driver_id", "started_at"),)

    driver_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("driver_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    duration_seconds: Mapped[int | None] = mapped_column(Integer)
