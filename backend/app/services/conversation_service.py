"""Conversation lifecycle (Phase 14 spec §2-8, §14-15, §56) — get-or-create,
listing, and the participant/writability checks every other chat service
(MessageService, AttachmentService) delegates back to here rather than
duplicating.

MVP conversations are always anchored to an order the caller is a
legitimate party of (spec §3, §14) — there is no cold-messaging endpoint.
`SupportTicket` conversations are the one exception and are created by
`SupportService`, not here.
"""

# Deferred annotation evaluation (PEP 563) — see notification_service.py's
# module docstring for why this is needed: `list_for_user`'s return type
# below is `Page[Conversation]` (a Pydantic generic subscripted with a raw
# SQLAlchemy ORM class), and evaluating that annotation eagerly crashes
# under this project's pinned Pydantic version even though it's never used
# as a response_model.
from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.core.exceptions import (
    ChatNotAllowedError,
    ConversationNotFoundError,
    OrderNotFoundError,
)
from app.models.conversation import Conversation, ConversationParticipant
from app.models.enums import ConversationParticipantRole, ConversationStatus, ConversationType
from app.models.order import Order
from app.models.user import User
from app.repositories.conversation_repository import (
    ConversationParticipantRepository,
    ConversationRepository,
)
from app.repositories.delivery_repository import (
    DeliveryRequestRepository,
    DriverAssignmentRepository,
)
from app.repositories.order_repository import OrderRepository
from app.schemas.conversation import ConversationCreate
from app.schemas.pagination import Page

# Order statuses a conversation is frozen (read-only) past — the same
# terminal set Phase 13's DeliveryChatService used for delivery chat,
# generalized to every order-linked conversation type.
_ORDER_TERMINAL_STATUSES = frozenset({"COMPLETED", "CANCELLED"})


class ConversationService:
    def __init__(self, db: Session):
        self.db = db
        self.conversations = ConversationRepository(db)
        self.participants = ConversationParticipantRepository(db)
        self.orders = OrderRepository(db)
        self.delivery_requests = DeliveryRequestRepository(db)
        self.assignments = DriverAssignmentRepository(db)

    # -- get-or-create --------------------------------------------------

    def get_or_create(self, user: User, payload: ConversationCreate) -> Conversation:
        if payload.type == ConversationType.SUPPORT:
            raise ChatNotAllowedError(
                "Support conversations are created by filing a support ticket"
            )
        if payload.order_id is None:
            raise OrderNotFoundError("order_id is required for this conversation type")

        order = self.orders.get(payload.order_id)
        if order is None:
            raise OrderNotFoundError("Order not found")

        if payload.type == ConversationType.BUYER_FARMER:
            self._assert_party(user, order.buyer.user_id, order.farmer.user_id)
            existing = self.conversations.find_existing(type=payload.type, order_id=order.id)
            if existing is not None:
                return existing
            participants = [
                (order.buyer.user_id, ConversationParticipantRole.BUYER),
                (order.farmer.user_id, ConversationParticipantRole.FARMER),
            ]
            return self._create(payload.type, order=order, participants=participants)

        # BUYER_DRIVER / FARMER_DRIVER both need an actively-assigned driver
        # on this order's delivery — there is nobody to chat with before
        # that (spec §3's "active order/delivery bilan bog'langan").
        delivery_request = self.delivery_requests.get_by_order(order.id)
        if delivery_request is None:
            raise OrderNotFoundError("This order has no delivery to chat about")
        assignment = self.assignments.get_active_by_delivery_request(delivery_request.id)
        if assignment is None:
            raise OrderNotFoundError("No driver is currently assigned to this delivery")
        driver_user_id = assignment.driver.user_id

        if payload.type == ConversationType.BUYER_DRIVER:
            self._assert_party(user, order.buyer.user_id, driver_user_id)
            participants = [
                (order.buyer.user_id, ConversationParticipantRole.BUYER),
                (driver_user_id, ConversationParticipantRole.DRIVER),
            ]
        else:  # FARMER_DRIVER
            self._assert_party(user, order.farmer.user_id, driver_user_id)
            participants = [
                (order.farmer.user_id, ConversationParticipantRole.FARMER),
                (driver_user_id, ConversationParticipantRole.DRIVER),
            ]

        existing = self.conversations.find_existing(
            type=payload.type, delivery_id=delivery_request.id
        )
        if existing is not None:
            self._sync_driver_participant(existing, driver_user_id)
            return existing
        return self._create(
            payload.type, order=order, delivery_id=delivery_request.id, participants=participants
        )

    def _assert_party(self, user: User, *allowed_user_ids: uuid.UUID) -> None:
        if user.id not in allowed_user_ids:
            raise ChatNotAllowedError("You are not a participant of this order")

    def _create(
        self,
        type: ConversationType,
        *,
        order: Order,
        participants: list[tuple[uuid.UUID, ConversationParticipantRole]],
        delivery_id: uuid.UUID | None = None,
    ) -> Conversation:
        conversation = Conversation(
            type=type, order_id=order.id, delivery_id=delivery_id, status=ConversationStatus.ACTIVE
        )
        self.db.add(conversation)
        self.db.flush()
        for user_id, role in participants:
            self.db.add(
                ConversationParticipant(conversation_id=conversation.id, user_id=user_id, role=role)
            )
        self.db.commit()
        self.db.refresh(conversation)
        return conversation

    def _sync_driver_participant(
        self, conversation: Conversation, driver_user_id: uuid.UUID
    ) -> None:
        """A delivery reassignment (Phase 11/13) swaps which driver is
        active — an existing BUYER_DRIVER/FARMER_DRIVER conversation for
        that same delivery must swap its DRIVER participant too, or the
        old (now-unassigned) driver would keep chat access forever."""
        current = [
            p
            for p in self.participants.list_for_conversation(conversation.id)
            if p.role == ConversationParticipantRole.DRIVER
        ]
        if any(p.user_id == driver_user_id for p in current):
            return
        for stale in current:
            self.db.delete(stale)
        self.db.add(
            ConversationParticipant(
                conversation_id=conversation.id,
                user_id=driver_user_id,
                role=ConversationParticipantRole.DRIVER,
            )
        )
        self.db.commit()

    # -- reads ------------------------------------------------------------

    def get_owned(self, conversation_id: uuid.UUID, user: User) -> Conversation:
        conversation = self.conversations.get_with_participants(conversation_id)
        if conversation is None:
            raise ConversationNotFoundError("Conversation not found")
        self.assert_participant(conversation, user.id)
        return conversation

    def assert_participant(self, conversation: Conversation, user_id: uuid.UUID) -> None:
        if not any(p.user_id == user_id for p in conversation.participants):
            raise ChatNotAllowedError("You are not a participant of this conversation")

    def is_writable(self, conversation: Conversation) -> bool:
        """Read-only after the linked order finishes (spec §15) — computed
        from live order status rather than a stored transition, so nothing
        needs to hook into `OrderStatusService.transition()` to keep it in
        sync."""
        if conversation.status != ConversationStatus.ACTIVE:
            return False
        if conversation.order_id is None:
            return True
        order = self.orders.get(conversation.order_id)
        return order is not None and order.status.value not in _ORDER_TERMINAL_STATUSES

    def close(self, conversation: Conversation) -> None:
        conversation.status = ConversationStatus.CLOSED
        self.db.commit()

    def list_for_user(self, user: User, *, page: int, page_size: int) -> Page[Conversation]:
        items, total = self.conversations.list_for_user_paginated(
            user.id, page=page, page_size=page_size
        )
        return Page.of(items, page=page, page_size=page_size, total=total)

    def admin_list(
        self, *, type: ConversationType | None, page: int, page_size: int
    ) -> Page[Conversation]:
        items, total = self.conversations.list_admin_paginated(
            type=type, page=page, page_size=page_size
        )
        return Page.of(items, page=page, page_size=page_size, total=total)

    def admin_get(self, conversation_id: uuid.UUID) -> Conversation:
        conversation = self.conversations.get_with_participants(conversation_id)
        if conversation is None:
            raise ConversationNotFoundError("Conversation not found")
        return conversation

    def mark_read(self, conversation: Conversation, user: User) -> None:
        participant = self.participants.get_for_user(conversation.id, user.id)
        if participant is None:
            raise ChatNotAllowedError("You are not a participant of this conversation")
        participant.last_read_at = datetime.now(UTC)
        self.db.commit()
