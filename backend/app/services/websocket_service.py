"""Channel authorization for the generic WebSocket endpoint (Phase 9 spec
§10-12). A connected user may only subscribe to channels they have a
legitimate reason to see:

- `user:{id}` — only their own; auto-subscribed at connect, never requested
  through the subscribe protocol.
- `order:{id}` — the order's buyer, its farmer, its currently-assigned
  driver, or an admin.
- `delivery:{id}` — same participant set, resolved via the delivery
  request's order.
- `driver:{id}` — only that driver themselves, or an admin.
"""

import uuid

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.conversation import ConversationParticipant
from app.models.enums import UserRole
from app.models.user import User
from app.repositories.delivery_repository import DeliveryRequestRepository
from app.repositories.driver_repository import DriverProfileRepository
from app.repositories.order_repository import OrderRepository

_VALID_KINDS = frozenset({"user", "order", "delivery", "driver", "conversation"})
# Phase 25 — no live delivery/driver ever exists while the feature is off (no
# order can reach a driver-dispatch state, see CheckoutService.checkout), so
# these channels would already deny everyone in practice; this just makes
# that explicit and skips the DB lookups that would otherwise run on every
# subscribe attempt.
_DRIVER_LOGISTICS_KINDS = frozenset({"delivery", "driver"})


class WebSocketService:
    def __init__(self, db: Session):
        self.db = db
        self.orders = OrderRepository(db)
        self.delivery_requests = DeliveryRequestRepository(db)
        self.drivers = DriverProfileRepository(db)

    def can_subscribe(self, user: User, channel: str) -> bool:
        if ":" not in channel:
            return False
        kind, raw_id = channel.split(":", 1)
        if kind not in _VALID_KINDS:
            return False
        if kind in _DRIVER_LOGISTICS_KINDS and not get_settings().driver_logistics_enabled:
            return False
        try:
            target_id = uuid.UUID(raw_id)
        except ValueError:
            return False

        if kind == "user":
            return target_id == user.id
        if user.role == UserRole.ADMIN:
            return True
        if kind == "order":
            return self.is_order_participant(target_id, user)
        if kind == "delivery":
            delivery_request = self.delivery_requests.get(target_id)
            if delivery_request is None:
                return False
            return self.is_order_participant(delivery_request.order_id, user)
        if kind == "driver":
            driver = self.drivers.get_by_user_id(user.id)
            return driver is not None and driver.id == target_id
        if kind == "conversation":
            return (
                self.db.query(ConversationParticipant)
                .filter(
                    ConversationParticipant.conversation_id == target_id,
                    ConversationParticipant.user_id == user.id,
                )
                .first()
                is not None
            )
        return False

    def is_order_participant(self, order_id: uuid.UUID, user: User) -> bool:
        order = self.orders.get(order_id)
        if order is None:
            return False
        if order.buyer.user_id == user.id or order.farmer.user_id == user.id:
            return True
        if order.delivery_request is not None:
            active = next(
                (a for a in order.delivery_request.assignments if a.cancelled_at is None), None
            )
            if active is not None and active.driver.user_id == user.id:
                return True
        return False
