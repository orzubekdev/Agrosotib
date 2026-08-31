"""Domain event emission (Phase 9 spec §3-9, §13, §45, §62).

`emit_order_event` is called from exactly one place —
`OrderStatusService.transition()` — so every order-lifecycle status change,
regardless of which of the ~10 calling services triggered it, produces
exactly one `OrderEvent` log row + one `OutboxEvent` row, with no extra
wiring needed in any of those callers.

Two durability tiers, matching what the outbox pattern is actually for:

- `OrderEvent` (audit log / `GET /orders/{id}/events` catch-up) and
  `OutboxEvent` (durable provider fan-out — `workers/outbox_worker.py`) are
  written in the *same DB transaction* as the status change, so spec §5's
  "Transaction rollback bo'lsa event yuborilmasin" holds for free: a rolled
  back transaction takes both rows with it.
- The realtime WebSocket push is buffered on `Session.info` and flushed by an
  `after_commit` hook (`app/core/realtime_hooks.py`) — so it only ever fires
  for a transition that actually committed, without every caller needing to
  be `async` or to remember an extra step.

In-app `Notification` rows for order/driver events are still created
synchronously by the calling service (unchanged since Phase 7/8) — that path
already works and is already tested; this module adds the *new* things this
phase asks for (durable event log, retryable provider fan-out, realtime
push) alongside it rather than replacing it. The one exception is SLA
warnings (`emit_driver_event` used by the SLA worker), which have no
existing synchronous notifier — those genuinely rely on the outbox worker's
`InAppNotificationProvider` for their in-app row.
"""

import uuid
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.models.order import Order
from app.models.order_event import OrderEvent
from app.models.outbox_event import OutboxEvent
from app.repositories.order_event_repository import OrderEventRepository
from app.services.outbox_service import OutboxService

_PENDING_BROADCASTS_KEY = "_pending_broadcasts"


class EventService:
    def __init__(self, db: Session):
        self.db = db
        self.order_events = OrderEventRepository(db)
        self.outbox = OutboxService(db)

    def emit_order_event(
        self,
        order: Order,
        *,
        event_type: str,
        actor_id: uuid.UUID | None,
        metadata: dict | None = None,
    ) -> OrderEvent:
        metadata = metadata or {}
        log_entry = OrderEvent(
            order_id=order.id,
            event_type=event_type,
            actor_id=actor_id,
            payload={"status": order.status.value, **metadata},
        )
        self.order_events.create(log_entry)

        self.outbox.enqueue(
            event_type=event_type,
            aggregate_type="order",
            aggregate_id=order.id,
            payload={
                "event_id": str(log_entry.id),
                "order_id": str(order.id),
                "status": order.status.value,
                "metadata": metadata,
            },
        )

        timestamp = datetime.now(UTC).isoformat()
        ws_event = {
            "event": "ORDER_STATUS_CHANGED",
            "order_id": str(order.id),
            "status": order.status.value,
            "timestamp": timestamp,
        }
        self._buffer_broadcast(f"order:{order.id}", ws_event)
        if order.delivery_request is not None:
            self._buffer_broadcast(f"delivery:{order.delivery_request.id}", ws_event)
        for user_id in self._order_participant_user_ids(order):
            self._buffer_broadcast(f"user:{user_id}", ws_event)

        return log_entry

    def emit_driver_event(
        self, *, event_type: str, driver_id: uuid.UUID, payload: dict
    ) -> OutboxEvent:
        """Driver-facing realtime events not tied to an order-status
        transition — NEW_DRIVER_JOB/OFFER_EXPIRED/OFFER_CANCELLED (spec §42,
        §44) and DELIVERY_DELAY_WARNING (spec §50, from the SLA worker)."""
        event = self.outbox.enqueue(
            event_type=event_type, aggregate_type="driver", aggregate_id=driver_id, payload=payload
        )
        self._buffer_broadcast(f"driver:{driver_id}", {"event": event_type, **payload})
        return event

    def emit_delivery_event(
        self, *, delivery_request_id: uuid.UUID, event_type: str, payload: dict
    ) -> None:
        """Realtime push on the `delivery:{id}` channel for events that
        aren't an order-status transition — chat messages (Phase 13 spec
        §58-59). No outbox row: a chat message is already durably persisted
        in `delivery_messages` itself, so there's nothing extra to retry-fan-
        out (unlike NEW_DRIVER_JOB, which only ever existed as a push)."""
        self._buffer_broadcast(f"delivery:{delivery_request_id}", {"event": event_type, **payload})

    def emit_conversation_event(
        self, *, conversation_id: uuid.UUID, event_type: str, payload: dict
    ) -> None:
        """Realtime push on the `conversation:{id}` channel (Phase 14 spec
        §9, §12, §89) — message.created, typing.start/stop, and presence
        changes. No outbox row, same reasoning as `emit_delivery_event`: a
        chat message is already durably persisted in `messages` itself,
        and typing/presence are explicitly never persisted at all (spec
        §12, §90)."""
        self._buffer_broadcast(f"conversation:{conversation_id}", {"event": event_type, **payload})

    def emit_user_event(
        self, *, event_type: str, user_id: uuid.UUID, payload: dict, durable: bool = True
    ) -> None:
        """Financial events not tied to an order-status transition —
        PAYMENT_CREATED/SUCCESS/FAILED, REFUND_CREATED/COMPLETED,
        PAYOUT_CREATED/COMPLETED, WALLET_UPDATED (Phase 10 spec §60). Pushed
        straight to the user's own `user:{id}` channel — the same channel
        the notification bell (Phase 9) already listens on, so a new
        payment/refund/payout notification refreshes the bell instantly
        instead of waiting for the buyer's next poll. `durable=False` skips
        the outbox row for events that are purely a "go refetch" nudge with
        no independent value as an audit record (avoids bloating the outbox
        with one row per wallet ping)."""
        if durable:
            self.outbox.enqueue(
                event_type=event_type,
                aggregate_type="user",
                aggregate_id=user_id,
                payload=payload,
            )
        self._buffer_broadcast(f"user:{user_id}", {"event": event_type, **payload})

    def _order_participant_user_ids(self, order: Order) -> list[uuid.UUID]:
        ids = [order.buyer.user_id, order.farmer.user_id]
        if order.delivery_request is not None:
            active = next(
                (a for a in order.delivery_request.assignments if a.cancelled_at is None), None
            )
            if active is not None:
                ids.append(active.driver.user_id)
        return ids

    def _buffer_broadcast(self, channel: str, event: dict) -> None:
        pending = self.db.info.setdefault(_PENDING_BROADCASTS_KEY, [])
        pending.append((channel, event))
