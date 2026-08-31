"""Order state machine (Phase 7 spec §44) — the only place `Order.status` is
allowed to change. No route/service sets `order.status = ...` directly;
everything goes through `transition()`, so every change is graph-checked and
logged to `order_status_history` (spec §21) in one place.
"""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core.exceptions import InvalidOrderTransitionError
from app.models.enums import (
    AnalyticsActorType,
    AnalyticsEntityType,
    AnalyticsEventType,
    LedgerTransactionType,
    NotificationType,
    OrderGroupStatus,
    OrderStatus,
    TransactionType,
    WalletOwnerType,
)
from app.models.order import Order, OrderStatusHistory
from app.models.order_group import OrderGroup
from app.models.payment import Transaction
from app.repositories.ledger_repository import FinancialTransactionRepository
from app.repositories.payment_repository import PaymentRepository
from app.services.analytics_event_service import AnalyticsEventService
from app.services.commission_service import CommissionService
from app.services.escrow_service import EscrowService
from app.services.event_service import EventService
from app.services.notification_service import NotificationService
from app.services.wallet_service import WalletService

# Statuses in which a paid order can be cancelled from — a farmer earning
# was already credited PENDING at payment time (PaymentService._post_to_
# ledger) for any order that reached CONFIRMED, so cancelling from any of
# these needs the wallet reversal; PENDING itself never had a successful
# payment yet, so it's excluded (nothing to reverse). DRIVER_SEARCHING is
# included too (Phase 13 spec §67-68's no-driver-found cancellation) — by
# the time an order reaches it, it has already passed through CONFIRMED.
_CANCELLABLE_AFTER_PAYMENT = frozenset(
    {OrderStatus.CONFIRMED, OrderStatus.FARMER_ACCEPTED, OrderStatus.DRIVER_SEARCHING}
)

# Union of every delivery method's legal path (PICKUP/FARMER_DELIVERY skip the
# driver-specific states entirely — docs/business-logic.md §2). CANCELLED is
# only reachable from the three states the buyer-cancellation business rule
# allows (spec §22/§3); every other status "default rejects" cancellation.
TRANSITIONS: dict[OrderStatus, frozenset[OrderStatus]] = {
    OrderStatus.PENDING: frozenset({OrderStatus.CONFIRMED, OrderStatus.CANCELLED}),
    OrderStatus.CONFIRMED: frozenset({OrderStatus.FARMER_ACCEPTED, OrderStatus.CANCELLED}),
    OrderStatus.FARMER_ACCEPTED: frozenset({OrderStatus.PREPARING, OrderStatus.CANCELLED}),
    OrderStatus.PREPARING: frozenset({OrderStatus.READY_FOR_PICKUP}),
    OrderStatus.READY_FOR_PICKUP: frozenset(
        {OrderStatus.DRIVER_SEARCHING, OrderStatus.DELIVERED, OrderStatus.COMPLETED}
    ),
    # DRIVER_SEARCHING -> CANCELLED (Phase 13 spec §67-68): only reachable
    # once the delivery request itself has gone FAILED (search permanently
    # exhausted) — OrderService.cancel_order() gates on that, this is just
    # the state-graph edge that makes the transition legal at all.
    OrderStatus.DRIVER_SEARCHING: frozenset({OrderStatus.DRIVER_ASSIGNED, OrderStatus.CANCELLED}),
    # DRIVER_ASSIGNED/DRIVER_ARRIVED -> DRIVER_SEARCHING: the assigned driver
    # cancelled (Phase 8 spec §51) and the request goes back to matching —
    # not a buyer-facing cancellation, the order itself is still alive.
    OrderStatus.DRIVER_ASSIGNED: frozenset(
        {OrderStatus.DRIVER_ARRIVED, OrderStatus.PICKED_UP, OrderStatus.DRIVER_SEARCHING}
    ),
    OrderStatus.DRIVER_ARRIVED: frozenset({OrderStatus.PICKED_UP, OrderStatus.DRIVER_SEARCHING}),
    OrderStatus.PICKED_UP: frozenset({OrderStatus.IN_TRANSIT}),
    OrderStatus.IN_TRANSIT: frozenset({OrderStatus.DELIVERED}),
    OrderStatus.DELIVERED: frozenset({OrderStatus.COMPLETED}),
    OrderStatus.CANCELLED: frozenset(),
    OrderStatus.COMPLETED: frozenset(),
}

_TERMINAL = frozenset({OrderStatus.COMPLETED, OrderStatus.CANCELLED})


class OrderStatusService:
    def __init__(self, db: Session):
        self.db = db
        self.commission = CommissionService()
        self.events = EventService(db)
        self.wallets = WalletService(db)
        self.notifications = NotificationService(db)
        self.ledger_transactions = FinancialTransactionRepository(db)
        self.payments = PaymentRepository(db)
        self.analytics = AnalyticsEventService(db)

    def transition(
        self,
        order: Order,
        new_status: OrderStatus,
        *,
        changed_by_user_id: uuid.UUID | None,
        note: str | None = None,
        event_metadata: dict | None = None,
    ) -> Order:
        allowed = TRANSITIONS.get(order.status, frozenset())
        if new_status not in allowed:
            raise InvalidOrderTransitionError(
                f"Cannot move order from {order.status} to {new_status}"
            )

        old_status = order.status
        order.status = new_status
        now = datetime.now(UTC)
        analytics_event = {
            OrderStatus.CONFIRMED: AnalyticsEventType.ORDER_CONFIRMED,
            OrderStatus.CANCELLED: AnalyticsEventType.ORDER_CANCELLED,
            OrderStatus.COMPLETED: AnalyticsEventType.ORDER_COMPLETED,
        }.get(new_status)
        if analytics_event is not None:
            self.analytics.track(
                analytics_event,
                actor_type=AnalyticsActorType.SYSTEM,
                entity_type=AnalyticsEntityType.ORDER,
                user_id=changed_by_user_id,
                entity_id=order.id,
            )
        if new_status == OrderStatus.CONFIRMED:
            order.confirmed_at = now
        elif new_status == OrderStatus.CANCELLED:
            order.cancelled_at = now
            if old_status in _CANCELLABLE_AFTER_PAYMENT:
                self._reverse_farmer_pending_earning(order)
        elif new_status == OrderStatus.COMPLETED:
            order.completed_at = now
            self._create_farmer_payout(order)
            self._release_farmer_earning(order)

        self.db.add(
            OrderStatusHistory(
                order_id=order.id,
                old_status=old_status,
                new_status=new_status,
                changed_by_user_id=changed_by_user_id,
                note=note,
            )
        )
        self.db.flush()

        # Event system + outbox (Phase 9 spec §3-9, §13) — one event per
        # transition, written in this same not-yet-committed transaction so
        # a rollback takes it with it. Realtime WebSocket delivery and
        # provider fan-out both key off this call; see EventService's
        # docstring for the full flow.
        self.events.emit_order_event(
            order,
            event_type=f"ORDER_{new_status.value}",
            actor_id=changed_by_user_id,
            metadata=event_metadata,
        )
        return order

    def _create_farmer_payout(self, order: Order) -> None:
        """Farmer payout is recognized when the order completes, not at
        payment time (spec §31) — the buyer's payment and the platform's
        commission are already ledgered at payment time (PaymentService);
        this is the third and final leg for this order's revenue."""
        payout = self._farmer_payout_amount(order)
        self.db.add(
            Transaction(
                order_id=order.id,
                user_id=order.farmer.user_id,
                type=TransactionType.FARMER_PAYOUT,
                amount=payout,
                currency=order.currency,
                description=f"Farmer payout for {order.order_number}",
            )
        )

    def _farmer_payout_amount(self, order: Order) -> Decimal:
        """Spec §42 — uses the commission rate frozen on the order's
        payment at payment time (`Payment.commission_rate_snapshot`), not
        today's flat/rule rate, so this always agrees with the amount
        `PaymentService._post_to_ledger` already credited to the farmer's
        pending balance for this exact order."""
        payment = self.payments.get_by_order(order.id)
        rate = payment.commission_rate_snapshot if payment else None
        return CommissionService.snapshot_or_default(rate).farmer_payout(
            Decimal(str(order.subtotal))
        )

    def _has_pending_farmer_earning(self, order: Order) -> bool:
        """Guards the wallet release/reversal below against an order that
        never actually went through `PaymentService.pay()` — e.g. a test
        fixture (or some future caller) that drives the state machine
        directly via `transition()` without a real payment. Without this
        check, releasing/reversing an amount that was never credited PENDING
        in the first place would either push `pending_balance` negative
        (violating its DB check constraint) or, if clamped, silently
        materialize `available_balance` out of nowhere — both wrong. Cheap:
        one indexed lookup, and only on the two transitions that need it."""
        entries = self.ledger_transactions.list_by_reference(
            reference_type="order", reference_id=order.id
        )
        return any(e.type == LedgerTransactionType.FARMER_EARNING for e in entries)

    def _release_farmer_earning(self, order: Order) -> None:
        """Phase 10 spec §23 (extended Phase 18 spec §27-31, §89) — the
        farmer's earning (already posted to the ledger as one
        FARMER_EARNING row at payment time, `PaymentService._post_to_
        ledger` — not repeated here, or `ReconciliationService.
        check_order_balance`'s per-order sum would double-count it) moves
        pending -> available in the wallet once the order completes and
        its escrow releases (`EscrowService.start_release` — instantly if
        `escrow_release_delay_hours` is 0, the pre-Phase-18 default, or
        after a configurable hold otherwise). Purely a wallet-balance
        mechanic once escrow actually releases, so no second ledger entry
        is posted for it."""
        EscrowService(self.db).start_release(order)

    def _reverse_farmer_pending_earning(self, order: Order) -> None:
        """The order was cancelled after payment but before completion —
        the farmer's pending earning for it is written back off (spec §23:
        it only ever becomes AVAILABLE at COMPLETED, which this order will
        now never reach)."""
        if not self._has_pending_farmer_earning(order):
            return
        amount = self._farmer_payout_amount(order)
        self.wallets.reverse_pending(
            WalletOwnerType.FARMER,
            order.farmer_id,
            amount,
            description=f"Order {order.order_number} cancelled — pending earning reversed",
        )
        self.notifications.create(
            order.farmer.user_id,
            NotificationType.ORDER_CANCELLED,
            "Kutilayotgan daromad bekor qilindi",
            f"{order.order_number} bekor qilindi — kutilayotgan daromad qaytarib olindi",
        )

    def recompute_group_status(self, order_group: OrderGroup) -> OrderGroup:
        """Derives OrderGroup.status from its member orders (spec §36) —
        never set directly, always recomputed after an order transition."""
        statuses = [o.status for o in order_group.orders]
        if not statuses:
            return order_group

        if all(s == OrderStatus.PENDING for s in statuses):
            order_group.status = OrderGroupStatus.PENDING
        elif all(s == OrderStatus.COMPLETED for s in statuses):
            order_group.status = OrderGroupStatus.COMPLETED
        elif all(s == OrderStatus.CANCELLED for s in statuses):
            order_group.status = OrderGroupStatus.CANCELLED
        elif all(s in _TERMINAL for s in statuses):
            order_group.status = OrderGroupStatus.PARTIALLY_COMPLETED
        else:
            order_group.status = OrderGroupStatus.PROCESSING

        self.db.flush()
        return order_group
