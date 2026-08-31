"""Unified chat system (Phase 14 spec §2-7) — the single source of truth for
every kind of in-app messaging: buyer<->farmer, buyer<->driver, farmer<->
driver, and support. Replaces two narrower, phase-specific predecessors:
Phase 13's `DeliveryMessage` (buyer<->driver only, one row per delivery
request) and Phase 11's `SupportTicketMessage` (support only) — both are
retired in this migration in favor of one `Conversation`/`Message` model,
consistent with this codebase's own "don't duplicate, consolidate under one
model when the concept is genuinely the same" precedent (e.g. Phase 12's
`checkout_sessions` non-table). See docs/database.md §17 for the full
reasoning.

No `message_read_status` table (deliberately not built — see docs/database.md
§17.3): every conversation here has at most two concurrently-active
participants (even SUPPORT — one user + whichever single admin currently
owns the ticket), so `ConversationParticipant.last_read_at` alone fully
determines the read status of every message in the conversation (any message
with `created_at <= last_read_at` is READ) — a separate per-message-per-user
table would just duplicate that same fact.
"""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.models.base import Base, TimestampMixin, UUIDMixin
from app.models.enums import (
    ConversationParticipantRole,
    ConversationStatus,
    ConversationType,
    MessageType,
)


class Conversation(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "conversations"

    type: Mapped[ConversationType] = mapped_column(
        Enum(ConversationType, name="conversation_type"), nullable=False, index=True
    )
    # MVP conversations are always anchored to the active order/delivery
    # that justified the two parties being able to talk at all (spec §3) —
    # SUPPORT conversations have neither. Both nullable, at most one set for
    # any non-SUPPORT type in practice (a BUYER_DRIVER conversation is
    # delivery-scoped, not order-scoped, since the order may outlive one
    # specific delivery attempt after a reassignment).
    order_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("orders.id", ondelete="SET NULL"), index=True
    )
    delivery_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("delivery_requests.id", ondelete="SET NULL"), index=True
    )
    status: Mapped[ConversationStatus] = mapped_column(
        Enum(ConversationStatus, name="conversation_status"),
        nullable=False,
        default=ConversationStatus.ACTIVE,
        index=True,
    )

    participants: Mapped[list["ConversationParticipant"]] = relationship(
        back_populates="conversation", cascade="all, delete-orphan", passive_deletes=True
    )
    messages: Mapped[list["Message"]] = relationship(
        back_populates="conversation",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="Message.created_at",
    )


class ConversationParticipant(UUIDMixin, Base):
    __tablename__ = "conversation_participants"

    conversation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role: Mapped[ConversationParticipantRole] = mapped_column(
        Enum(ConversationParticipantRole, name="conversation_participant_role"), nullable=False
    )
    joined_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    # Read receipts (spec §11) — the entire mechanism, see module docstring
    # for why no separate message_read_status table exists.
    last_read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    conversation: Mapped["Conversation"] = relationship(back_populates="participants")
    user: Mapped["User"] = relationship()


class Message(UUIDMixin, Base):
    __tablename__ = "messages"
    __table_args__ = (
        # Standard SQL unique-constraint semantics treat every NULL as
        # distinct, so this only actually constrains rows that *do* set a
        # client_message_id (spec §104) — no partial-index workaround
        # needed, unlike Phase 13's driver_assignments.idempotency_key.
        UniqueConstraint(
            "conversation_id", "client_message_id", name="uq_messages_conversation_client_id"
        ),
    )

    conversation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    sender_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    message_type: Mapped[MessageType] = mapped_column(
        Enum(MessageType, name="message_type"), nullable=False, default=MessageType.TEXT
    )
    content: Mapped[str] = mapped_column(Text, nullable=False)
    reply_to_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("messages.id", ondelete="SET NULL")
    )
    # Idempotency (spec §104) — a client-generated id, unique per
    # conversation when set; a retried send with the same key returns the
    # original message instead of creating a duplicate. Nullable because
    # SYSTEM messages and any server-originated message never set one.
    client_message_id: Mapped[str | None] = mapped_column(Text)
    # LOCATION messages carry lat/lng (and TEXT/IMAGE could carry small
    # extra metadata) here rather than overloading `content`'s shape per
    # message_type.
    message_metadata: Mapped[dict | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )
    edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    conversation: Mapped["Conversation"] = relationship(back_populates="messages")
    sender: Mapped["User"] = relationship()
    attachments: Mapped[list["MessageAttachment"]] = relationship(
        back_populates="message", cascade="all, delete-orphan", passive_deletes=True
    )
