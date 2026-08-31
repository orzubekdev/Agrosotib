import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.models.enums import (
    ConversationParticipantRole,
    ConversationStatus,
    ConversationType,
    MessageReportReason,
    MessageType,
)
from app.schemas.base import ORMBase


class ConversationCreate(BaseModel):
    """Get-or-create (spec §8's "conversation" concept has no separate
    create-vs-fetch distinction in this MVP — starting a chat about an
    order you're already a legitimate participant of always succeeds,
    idempotently). `order_id` is required for every type except SUPPORT,
    which is never created through this endpoint at all (a ticket creates
    its own conversation — see SupportService)."""

    type: ConversationType
    order_id: uuid.UUID | None = None


class ParticipantRead(ORMBase):
    user_id: uuid.UUID
    role: ConversationParticipantRole
    joined_at: datetime


class ConversationRead(ORMBase):
    id: uuid.UUID
    type: ConversationType
    order_id: uuid.UUID | None
    delivery_id: uuid.UUID | None
    status: ConversationStatus
    created_at: datetime
    updated_at: datetime


class MessageAttachmentRead(ORMBase):
    id: uuid.UUID
    content_type: str
    file_size: int
    url: str


class MessageRead(ORMBase):
    id: uuid.UUID
    conversation_id: uuid.UUID
    sender_id: uuid.UUID
    message_type: MessageType
    content: str
    reply_to_id: uuid.UUID | None
    created_at: datetime
    edited_at: datetime | None
    deleted_at: datetime | None
    # Computed, not stored (docs/database.md §17.3) — SENT/DELIVERED/READ,
    # derived from the recipient's `last_read_at` + live presence.
    status: str
    attachments: list[MessageAttachmentRead] = Field(default_factory=list)


class ConversationSummary(ORMBase):
    """One row of `GET /api/v1/conversations` (spec §56) — the conversation
    itself plus the two derived fields a conversation list actually needs
    to render without N+1 follow-up requests."""

    conversation: ConversationRead
    last_message: MessageRead | None
    unread_count: int


class MessageCreate(BaseModel):
    message_type: MessageType = MessageType.TEXT
    # Matches CHAT_MESSAGE_MAX_LENGTH's default (spec §81) — hardcoded here
    # rather than read from settings at class-definition time, same
    # precedent as Phase 13's DeliveryMessageCreate.
    content: str = Field(..., min_length=1, max_length=2000)
    reply_to_id: uuid.UUID | None = None
    client_message_id: str | None = Field(None, max_length=100)


class MessageUpdate(BaseModel):
    content: str = Field(..., min_length=1, max_length=2000)


class MessageSearchResult(ORMBase):
    id: uuid.UUID
    sender_id: uuid.UUID
    content: str
    created_at: datetime


class CursorPage(BaseModel):
    items: list[MessageRead]
    next_cursor: str | None = None


class MessageReportCreate(BaseModel):
    reason: MessageReportReason
    note: str | None = Field(None, max_length=1000)


class MessageReportRead(ORMBase):
    id: uuid.UUID
    message_id: uuid.UUID
    reporter_id: uuid.UUID
    reason: MessageReportReason
    note: str | None
    created_at: datetime


class UserBlockCreate(BaseModel):
    user_id: uuid.UUID


class UserBlockRead(ORMBase):
    id: uuid.UUID
    blocked_id: uuid.UUID
    created_at: datetime
