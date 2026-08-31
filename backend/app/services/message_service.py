"""Message send/list/edit/delete/search/report (Phase 14 spec §6-7, §9,
§20-22, §80-85). `ConversationService` owns participant/writability checks;
this service is what actually reads and writes `messages`.
"""

import re
import uuid
from datetime import UTC, datetime, timedelta

import redis
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import (
    ConversationClosedError,
    DuplicateMessageError,
    MessageEditNotAllowedError,
    MessageNotFoundError,
    MessageRateLimitError,
    UnsafeContentError,
    UserBlockedError,
)
from app.models.conversation import Conversation, Message
from app.models.enums import MessageType, NotificationType
from app.models.message_report import MessageReport
from app.models.user import User
from app.repositories.conversation_repository import (
    ConversationParticipantRepository,
    ConversationRepository,
    MessageRepository,
)
from app.repositories.message_report_repository import MessageReportRepository
from app.repositories.order_repository import OrderRepository
from app.repositories.user_block_repository import UserBlockRepository
from app.schemas.conversation import (
    MessageAttachmentRead,
    MessageCreate,
    MessageRead,
    MessageReportCreate,
    MessageUpdate,
)
from app.services.attachment_service import sign_attachment_url
from app.services.conversation_service import ConversationService
from app.services.event_service import EventService
from app.services.notification_service import NotificationService
from app.services.presence_service import PresenceService
from app.services.rate_limit_service import RateLimitService

# javascript:/data: (and any other non-http(s) scheme) are stripped — a
# chat bubble is rendered as plain text/linkified markdown on the client,
# never raw HTML, but this is a second, server-side layer (spec §83).
_UNSAFE_SCHEME_RE = re.compile(r"(?i)\b(javascript|data|vbscript):")


class MessageService:
    def __init__(self, db: Session, redis_client: redis.Redis):
        self.db = db
        self.settings = get_settings()
        self.conversations_repo = ConversationRepository(db)
        self.participants = ConversationParticipantRepository(db)
        self.messages = MessageRepository(db)
        self.reports = MessageReportRepository(db)
        self.orders = OrderRepository(db)
        self.blocks = UserBlockRepository(db)
        self.conversation_service = ConversationService(db)
        self.notifications = NotificationService(db)
        self.events = EventService(db)
        self.presence = PresenceService(redis_client)
        self.rate_limiter = RateLimitService(redis_client)

    # -- send -------------------------------------------------------------

    def send(
        self, conversation: Conversation, sender: User, payload: MessageCreate
    ) -> tuple[Message, bool]:
        """Returns `(message, created)` — `created=False` means an existing
        message with the same `client_message_id` was returned instead of
        a new one (spec §104's idempotent-retry case)."""
        self.conversation_service.assert_participant(conversation, sender.id)

        if payload.client_message_id:
            existing = self.messages.get_by_client_id(conversation.id, payload.client_message_id)
            if existing is not None:
                return existing, False

        if not self.conversation_service.is_writable(conversation):
            raise ConversationClosedError("This conversation is read-only")

        if _UNSAFE_SCHEME_RE.search(payload.content):
            raise UnsafeContentError("Message contains a disallowed link scheme")

        if not self.rate_limiter.hit(
            f"chat_rl:{sender.id}",
            limit=self.settings.chat_rate_limit_per_minute,
            window_seconds=60,
        ):
            raise MessageRateLimitError("You're sending messages too fast — slow down")

        self._assert_not_blocked(conversation, sender.id)

        message = Message(
            conversation_id=conversation.id,
            sender_id=sender.id,
            message_type=payload.message_type,
            content=payload.content,
            reply_to_id=payload.reply_to_id,
            client_message_id=payload.client_message_id,
        )
        try:
            self.db.add(message)
            self.db.flush()
        except Exception:
            self.db.rollback()
            if payload.client_message_id:
                existing = self.messages.get_by_client_id(
                    conversation.id, payload.client_message_id
                )
                if existing is not None:
                    return existing, False
            raise DuplicateMessageError("This message was already sent") from None

        self.conversations_repo.touch(conversation)
        self._notify_others(conversation, message)
        self.events.emit_conversation_event(
            conversation_id=conversation.id,
            event_type="message.created",
            payload={
                "message_id": str(message.id),
                "sender_id": str(sender.id),
                "content": message.content,
                "message_type": message.message_type.value,
                "created_at": message.created_at.isoformat() if message.created_at else None,
            },
        )
        self.db.commit()
        self.db.refresh(message)
        return message, True

    def _assert_not_blocked(self, conversation: Conversation, sender_id: uuid.UUID) -> None:
        """Blocking is overridden while the conversation is still tied to
        a live order/delivery (spec §23) — a block shouldn't be able to
        sever the only channel for an in-progress transaction."""
        if conversation.order_id is not None:
            order = self.orders.get(conversation.order_id)
            if order is not None and order.status.value not in ("COMPLETED", "CANCELLED"):
                return
        others = [p.user_id for p in conversation.participants if p.user_id != sender_id]
        for other_id in others:
            if self.blocks.is_blocked(other_id, sender_id) or self.blocks.is_blocked(
                sender_id, other_id
            ):
                raise UserBlockedError("Messaging is blocked between these users")

    def _notify_others(self, conversation: Conversation, message: Message) -> None:
        for participant in conversation.participants:
            if participant.user_id == message.sender_id:
                continue
            self.notifications.send_to_user(
                participant.user_id,
                NotificationType.NEW_CHAT_MESSAGE,
                "Yangi xabar",
                message.content[:200],
                data={"conversation_id": str(conversation.id), "message_id": str(message.id)},
            )

    def send_system_message(
        self, conversation: Conversation, *, sender_id: uuid.UUID, content: str
    ) -> Message:
        """Auto-generated content (spec §50's ticket-creation acknowledgement)
        — bypasses the participant/rate-limit/block checks a real user
        message goes through, since this never originates from user input.
        `sender_id` is the ticket's own owner (there's no separate "system"
        account) but `message_type=SYSTEM` still renders it visually
        distinct on the client rather than attributed as a normal reply."""
        message = Message(
            conversation_id=conversation.id,
            sender_id=sender_id,
            message_type=MessageType.SYSTEM,
            content=content,
        )
        self.db.add(message)
        self.conversations_repo.touch(conversation)
        self.db.commit()
        self.db.refresh(message)
        return message

    # -- read ---------------------------------------------------------------

    def list_messages(
        self, conversation: Conversation, viewer: User, *, before: datetime | None, limit: int = 50
    ) -> list[Message]:
        self.conversation_service.assert_participant(conversation, viewer.id)
        return self.messages.list_cursor(conversation.id, before=before, limit=limit)

    def search(self, conversation: Conversation, viewer: User, query: str) -> list[Message]:
        self.conversation_service.assert_participant(conversation, viewer.id)
        return self.messages.search(conversation.id, query)

    def to_read(self, message: Message, conversation: Conversation, viewer_id: uuid.UUID):
        """Builds the `MessageRead` schema — the one place that assembles
        the computed `status` field and signs attachment URLs, so every
        caller (buyer/farmer/driver conversations API, admin support API)
        gets identical behavior."""
        return MessageRead(
            id=message.id,
            conversation_id=message.conversation_id,
            sender_id=message.sender_id,
            message_type=message.message_type,
            content=message.content if message.deleted_at is None else "",
            reply_to_id=message.reply_to_id,
            created_at=message.created_at,
            edited_at=message.edited_at,
            deleted_at=message.deleted_at,
            status=self.message_status(message, conversation, viewer_id),
            attachments=[
                MessageAttachmentRead(
                    id=a.id,
                    content_type=a.content_type,
                    file_size=a.file_size,
                    url=sign_attachment_url(a.id),
                )
                for a in message.attachments
            ],
        )

    def message_status(
        self, message: Message, conversation: Conversation, viewer_id: uuid.UUID
    ) -> str:
        """SENT/DELIVERED/READ (spec §10) — computed, not stored. For the
        *other* participant's view of my own message: READ if they've read
        past this message's timestamp, DELIVERED if they're currently
        online (so it reached their device) but haven't read it yet, else
        SENT."""
        other = next((p for p in conversation.participants if p.user_id != message.sender_id), None)
        if other is None:
            return "SENT"
        if other.last_read_at is not None and other.last_read_at >= message.created_at:
            return "READ"
        if self.presence.is_online(other.user_id):
            return "DELIVERED"
        return "SENT"

    # -- edit / delete ------------------------------------------------------

    def _get_owned_message(
        self, conversation: Conversation, message_id: uuid.UUID, user_id: uuid.UUID
    ) -> Message:
        message = self.messages.get_in_conversation(message_id, conversation.id)
        if message is None:
            raise MessageNotFoundError("Message not found")
        if message.sender_id != user_id:
            raise MessageEditNotAllowedError("You can only edit/delete your own messages")
        return message

    def edit(
        self,
        conversation: Conversation,
        message_id: uuid.UUID,
        editor: User,
        payload: MessageUpdate,
    ) -> Message:
        message = self._get_owned_message(conversation, message_id, editor.id)
        if message.message_type != MessageType.TEXT:
            raise MessageEditNotAllowedError("Only text messages can be edited")
        if message.deleted_at is not None:
            raise MessageEditNotAllowedError("This message was deleted")
        window = timedelta(seconds=self.settings.message_edit_window_seconds)
        if datetime.now(UTC) - message.created_at > window:
            raise MessageEditNotAllowedError("The edit window for this message has passed")

        message.content = payload.content
        message.edited_at = datetime.now(UTC)
        self.db.commit()
        self.events.emit_conversation_event(
            conversation_id=conversation.id,
            event_type="message.edited",
            payload={"message_id": str(message.id), "content": message.content},
        )
        return message

    def delete(self, conversation: Conversation, message_id: uuid.UUID, remover: User) -> Message:
        message = self.messages.get_in_conversation(message_id, conversation.id)
        if message is None:
            raise MessageNotFoundError("Message not found")
        if message.sender_id != remover.id:
            raise MessageEditNotAllowedError("You can only delete your own messages")

        message.deleted_at = datetime.now(UTC)
        self.db.commit()
        self.events.emit_conversation_event(
            conversation_id=conversation.id,
            event_type="message.deleted",
            payload={"message_id": str(message.id)},
        )
        return message

    # -- report ---------------------------------------------------------------

    def report(
        self,
        conversation: Conversation,
        message_id: uuid.UUID,
        reporter: User,
        payload: MessageReportCreate,
    ) -> MessageReport:
        self.conversation_service.assert_participant(conversation, reporter.id)
        message = self.messages.get_in_conversation(message_id, conversation.id)
        if message is None:
            raise MessageNotFoundError("Message not found")

        report = MessageReport(
            message_id=message.id,
            reporter_id=reporter.id,
            reason=payload.reason,
            note=payload.note,
        )
        self.db.add(report)
        self.db.commit()
        self.db.refresh(report)
        return report
