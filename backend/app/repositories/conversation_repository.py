import uuid
from datetime import datetime

from sqlalchemy import func, or_, select
from sqlalchemy.orm import selectinload

from app.models.conversation import Conversation, ConversationParticipant, Message
from app.models.enums import ConversationType
from app.repositories.base import BaseRepository


class ConversationRepository(BaseRepository[Conversation]):
    model = Conversation

    def get_with_participants(self, conversation_id: uuid.UUID) -> Conversation | None:
        stmt = (
            select(Conversation)
            .where(Conversation.id == conversation_id)
            .options(selectinload(Conversation.participants))
        )
        return self.db.scalars(stmt).first()

    def find_existing(
        self,
        *,
        type: ConversationType,
        order_id: uuid.UUID | None = None,
        delivery_id: uuid.UUID | None = None,
    ) -> Conversation | None:
        """Get-or-create support (spec §8) — a conversation is keyed by
        (type, order_id) for BUYER_FARMER/FARMER_DRIVER and (type,
        delivery_id) for BUYER_DRIVER, whichever is relevant is passed."""
        stmt = select(Conversation).where(Conversation.type == type)
        if order_id is not None:
            stmt = stmt.where(Conversation.order_id == order_id)
        if delivery_id is not None:
            stmt = stmt.where(Conversation.delivery_id == delivery_id)
        return self.db.scalars(stmt.order_by(Conversation.created_at.desc())).first()

    def list_for_user_paginated(
        self, user_id: uuid.UUID, *, page: int, page_size: int
    ) -> tuple[list[Conversation], int]:
        base = (
            select(Conversation)
            .join(ConversationParticipant)
            .where(ConversationParticipant.user_id == user_id)
        )
        total = self.db.scalar(select(func.count()).select_from(base.subquery())) or 0
        items = list(
            self.db.scalars(
                base.options(selectinload(Conversation.participants))
                .order_by(Conversation.updated_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return items, total

    def list_admin_paginated(
        self, *, type: ConversationType | None, page: int, page_size: int
    ) -> tuple[list[Conversation], int]:
        """Admin monitoring surface (spec §96) — every conversation on the
        platform, optionally filtered by type."""
        base = select(Conversation)
        if type is not None:
            base = base.where(Conversation.type == type)

        total = self.db.scalar(select(func.count()).select_from(base.subquery())) or 0
        items = list(
            self.db.scalars(
                base.options(selectinload(Conversation.participants))
                .order_by(Conversation.updated_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return items, total

    def touch(self, conversation: Conversation) -> None:
        """Bumps `updated_at` on a new message so the conversation list
        sorts by most-recent-activity (spec §56)."""
        conversation.updated_at = func.now()
        self.db.flush()


class ConversationParticipantRepository(BaseRepository[ConversationParticipant]):
    model = ConversationParticipant

    def get_for_user(
        self, conversation_id: uuid.UUID, user_id: uuid.UUID
    ) -> ConversationParticipant | None:
        stmt = select(ConversationParticipant).where(
            ConversationParticipant.conversation_id == conversation_id,
            ConversationParticipant.user_id == user_id,
        )
        return self.db.scalars(stmt).first()

    def list_for_conversation(self, conversation_id: uuid.UUID) -> list[ConversationParticipant]:
        return list(
            self.db.scalars(
                select(ConversationParticipant).where(
                    ConversationParticipant.conversation_id == conversation_id
                )
            )
        )

    def remove(self, conversation_id: uuid.UUID, user_id: uuid.UUID) -> None:
        participant = self.get_for_user(conversation_id, user_id)
        if participant is not None:
            self.db.delete(participant)
            self.db.flush()

    def list_conversation_ids_for_user(self, user_id: uuid.UUID) -> list[uuid.UUID]:
        """Which `conversation:{id}` channels a presence change should be
        broadcast on for this user (spec §13's privacy scoping)."""
        stmt = select(ConversationParticipant.conversation_id).where(
            ConversationParticipant.user_id == user_id
        )
        return list(self.db.scalars(stmt))


class MessageRepository(BaseRepository[Message]):
    model = Message

    def get_in_conversation(
        self, message_id: uuid.UUID, conversation_id: uuid.UUID
    ) -> Message | None:
        stmt = select(Message).where(
            Message.id == message_id, Message.conversation_id == conversation_id
        )
        return self.db.scalars(stmt).first()

    def get_by_client_id(
        self, conversation_id: uuid.UUID, client_message_id: str
    ) -> Message | None:
        stmt = select(Message).where(
            Message.conversation_id == conversation_id,
            Message.client_message_id == client_message_id,
        )
        return self.db.scalars(stmt).first()

    def list_cursor(
        self, conversation_id: uuid.UUID, *, before: datetime | None, limit: int
    ) -> list[Message]:
        """Newest-first page for infinite-scroll-upward chat history (spec
        §85). `before` excludes anything at or after that timestamp."""
        stmt = select(Message).where(Message.conversation_id == conversation_id)
        if before is not None:
            stmt = stmt.where(Message.created_at < before)
        stmt = stmt.order_by(Message.created_at.desc()).limit(limit)
        return list(self.db.scalars(stmt))

    def search(self, conversation_id: uuid.UUID, query: str, *, limit: int = 50) -> list[Message]:
        stmt = (
            select(Message)
            .where(
                Message.conversation_id == conversation_id,
                Message.deleted_at.is_(None),
                Message.content.ilike(f"%{query}%"),
            )
            .order_by(Message.created_at.desc())
            .limit(limit)
        )
        return list(self.db.scalars(stmt))

    def last_for_conversation(self, conversation_id: uuid.UUID) -> Message | None:
        stmt = (
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at.desc())
            .limit(1)
        )
        return self.db.scalars(stmt).first()

    def unread_count(self, conversation_id: uuid.UUID, participant: ConversationParticipant) -> int:
        stmt = (
            select(func.count())
            .select_from(Message)
            .where(
                Message.conversation_id == conversation_id,
                Message.sender_id != participant.user_id,
                Message.deleted_at.is_(None),
            )
        )
        if participant.last_read_at is not None:
            stmt = stmt.where(Message.created_at > participant.last_read_at)
        return self.db.scalar(stmt) or 0

    def unread_count_for_user(self, user_id: uuid.UUID) -> int:
        """Total unread across every conversation the user participates in
        (spec §57) — one query rather than N per-conversation calls."""
        stmt = (
            select(func.count())
            .select_from(Message)
            .join(
                ConversationParticipant,
                ConversationParticipant.conversation_id == Message.conversation_id,
            )
            .where(
                ConversationParticipant.user_id == user_id,
                Message.sender_id != user_id,
                Message.deleted_at.is_(None),
                or_(
                    ConversationParticipant.last_read_at.is_(None),
                    Message.created_at > ConversationParticipant.last_read_at,
                ),
            )
        )
        return self.db.scalar(stmt) or 0

    def recent_message_count(self, sender_id: uuid.UUID, *, since: datetime) -> int:
        """Basic abuse-detection input (spec §82) — how many messages this
        user has sent very recently, across all conversations."""
        stmt = (
            select(func.count())
            .select_from(Message)
            .where(Message.sender_id == sender_id, Message.created_at >= since)
        )
        return self.db.scalar(stmt) or 0
