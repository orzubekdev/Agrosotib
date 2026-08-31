import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.models.base import Base, UUIDMixin


class DriverCooldown(UUIDMixin, Base):
    """A driver who just rejected an offer isn't re-offered ANY delivery
    until `expires_at` (Phase 13 spec §27-28) — distinct from the existing
    per-request exclusion in `driver_offers` (a driver is never re-offered
    the *same* request twice, regardless of cooldown). `DriverMatchingService`
    excludes any driver with a live row here from candidate search."""

    __tablename__ = "driver_cooldowns"
    __table_args__ = (Index("ix_driver_cooldowns_driver_expires", "driver_id", "expires_at"),)

    driver_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("driver_profiles.id", ondelete="CASCADE"), nullable=False
    )
    reason: Mapped[str] = mapped_column(String(50), nullable=False)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    driver: Mapped["DriverProfile"] = relationship()
