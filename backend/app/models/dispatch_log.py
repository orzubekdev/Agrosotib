"""Per-round dispatch audit trail (spec §61-62) — distinct from Phase 15's
`AnalyticsRepository.dispatch_stats()`, which is a date-range aggregate only.
This is the "why was this driver chosen" record: one row per dispatch
decision (batch sent, accepted, rejected, no-driver escalation, price
recalculated, surge activated), not per delivery."""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Numeric, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.models.base import Base, UUIDMixin


class DispatchLog(Base, UUIDMixin):
    __tablename__ = "dispatch_logs"

    delivery_request_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("delivery_requests.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    driver_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("driver_profiles.id", ondelete="SET NULL"), index=True
    )
    # Free string (e.g. "BATCH_SENT", "OFFER_ACCEPTED", "NO_DRIVER_RADIUS_EXPANDED",
    # "PRICE_RECALCULATED", "SURGE_ACTIVATED") — same open-taxonomy
    # convention as `OutboxEvent.event_type` (Phase 9), not an enum, since
    # this log is meant to grow without a migration each time.
    action: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    score: Mapped[float | None] = mapped_column(Numeric(6, 2))
    price: Mapped[float | None] = mapped_column(Numeric(12, 2))
    reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )
