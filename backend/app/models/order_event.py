import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, String
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.models.base import Base, UUIDMixin


class OrderEvent(UUIDMixin, Base):
    """Append-only event log for one order's lifecycle (Phase 9 spec §3-5,
    §45) — every `OrderStatusService.transition()` call writes exactly one
    row here (in the same DB transaction as the status change, so it can
    never exist without the transition it describes, and never records a
    transition that then rolled back). `id` doubles as the spec's `event_id`
    (UUID, unique by definition as the primary key) — admin/debug tooling and
    `GET /orders/{id}/events` both read this table; realtime delivery is a
    separate concern handled by the outbox row created alongside it."""

    __tablename__ = "order_events"
    __table_args__ = (Index("ix_order_events_order_id_created_at", "order_id", "created_at"),)

    order_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    event_type: Mapped[str] = mapped_column(String(100), nullable=False)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )

    order: Mapped["Order"] = relationship()
    actor: Mapped["User | None"] = relationship()
