import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, Index, Integer, String
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.models.base import Base, UUIDMixin
from app.models.enums import OutboxStatus


class OutboxEvent(UUIDMixin, Base):
    """Outbox pattern (Phase 9 spec §6-9) — written in the same DB transaction
    as the domain change it describes, so the event can never be lost to a
    crash between "state changed" and "event published" the way a direct
    fire-and-forget publish could be. A separate worker (`workers/
    outbox_worker.py`) claims PENDING rows, attempts delivery, and retries
    with backoff (`OUTBOX_RETRY_SECONDS`) up to `OUTBOX_MAX_ATTEMPTS` before
    giving up (FAILED — visible at GET /admin/events/failed)."""

    __tablename__ = "outbox_events"
    __table_args__ = (Index("ix_outbox_events_status_available_at", "status", "available_at"),)

    event_type: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    aggregate_type: Mapped[str] = mapped_column(String(50), nullable=False)
    aggregate_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False)
    status: Mapped[OutboxStatus] = mapped_column(
        Enum(OutboxStatus, name="outbox_status"), nullable=False, default=OutboxStatus.PENDING
    )
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    available_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(String(500))
    # Phase 11 spec §43 — admin "resolve" on a dead-lettered (FAILED) event:
    # acknowledges it without retrying, so it drops off the default
    # unresolved-only failed-events view. Independent of `status`, which
    # keeps recording the delivery outcome (FAILED) — resolving isn't a
    # delivery state, just an admin bookkeeping flag.
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
