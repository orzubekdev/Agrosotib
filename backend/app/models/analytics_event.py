"""The raw event stream analytics aggregation is built on (spec §2-4).
Deliberately separate from `OutboxEvent`/`OrderEvent` (Phase 9) — those exist
for realtime fan-out (websocket push, retry-on-failure, short-lived,
`resolved_at`-cleaned) and per-order audit respectively, neither of which is
a general "any actor did X to any entity" stream spanning users, drivers,
farmers, products, and payments. `AnalyticsEvent` carries none of the retry/
delivery-guarantee machinery `OutboxEvent` has — it's insert-only, written in
the same transaction as the action it records, and read only by aggregation
workers, never by anything requiring at-least-once delivery semantics."""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, Index, String
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.models.base import Base, UUIDMixin
from app.models.enums import AnalyticsActorType, AnalyticsEntityType, AnalyticsEventType


class AnalyticsEvent(Base, UUIDMixin):
    __tablename__ = "analytics_events"
    __table_args__ = (
        Index("ix_analytics_events_type_timestamp", "event_type", "timestamp"),
        Index("ix_analytics_events_entity", "entity_type", "entity_id"),
    )

    # Idempotency (spec §4) — client/caller-supplied, unique. Callers that
    # don't already have a natural idempotency key (e.g. an order id) get
    # one generated with uuid4() at the call site, same as
    # Message.client_message_id.
    event_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    event_type: Mapped[AnalyticsEventType] = mapped_column(
        Enum(AnalyticsEventType, name="analytics_event_type"), nullable=False, index=True
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    actor_type: Mapped[AnalyticsActorType] = mapped_column(
        Enum(AnalyticsActorType, name="analytics_actor_type"), nullable=False
    )
    entity_type: Mapped[AnalyticsEntityType] = mapped_column(
        Enum(AnalyticsEntityType, name="analytics_entity_type"), nullable=False
    )
    entity_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    # Never contains password/OTP/payment-credential/chat-content values
    # (spec §86-87, PII rule) — every call site in `analytics_hooks.py`
    # passes only ids, enum values, counts, and amounts.
    metadata_: Mapped[dict | None] = mapped_column("metadata", JSONB)
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )
