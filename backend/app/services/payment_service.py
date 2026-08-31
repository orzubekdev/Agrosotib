"""Payment architecture (Phase 7 spec §26-29, Phase 10 spec §8-17). Payment
amount is always `order.total_amount`, computed server-side at checkout from
order items + delivery fee + platform fee — the client never supplies an
amount, so there's nothing to "not trust" here (spec §9/§29).

`PaymentProvider`/`MockPaymentProvider` moved to `payment_provider.py`
(Phase 10 spec §54's file list) — re-exported here (`MockPaymentProvider`)
so existing call sites/tests importing it from this module keep working.

Every successful payment posts to *two* ledgers, deliberately: the original
Phase 7 `transactions` table (`_record_legacy_ledger`, unchanged — nothing
new reads it, kept only so nothing that already reads Phase 7-9 data
breaks) and the new Phase 10 double-entry `financial_transactions` +
`wallets` system (`_post_to_ledger`), which is what every new feature in
this phase (wallets, payouts, refunds, admin finance) is built on. See
`docs/business-logic.md` §13 for the full reasoning.
"""

from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import (
    DuplicateWebhookEventError,
    InvalidWebhookSignatureError,
    OrderNotFoundError,
    PaymentAlreadyPaidError,
    PaymentNotFoundError,
    PaymentNotRetryableError,
)
from app.models.enums import (
    AnalyticsActorType,
    AnalyticsEntityType,
    AnalyticsEventType,
    LedgerTransactionType,
    NotificationType,
    OrderStatus,
    PaymentMethod,
    PaymentProviderName,
    PaymentStatus,
    RecipientType,
    TransactionType,
    WalletOwnerType,
)
from app.models.order import Order
from app.models.payment import Payment, PaymentAttempt, PaymentWebhook, Transaction
from app.repositories.commission_rule_repository import CommissionRuleRepository
from app.repositories.order_repository import OrderRepository
from app.repositories.payment_repository import (
    PaymentAttemptRepository,
    PaymentRepository,
    PaymentWebhookRepository,
)
from app.repositories.stock_reservation_repository import StockReservationRepository
from app.services.analytics_event_service import AnalyticsEventService
from app.services.commission_service import CommissionService
from app.services.escrow_service import EscrowService
from app.services.event_service import EventService
from app.services.ledger_service import LedgerService, account_for
from app.services.notification_service import NotificationService
from app.services.order_status_service import OrderStatusService
from app.services.payment_provider import MockPaymentProvider, PaymentProvider, ProviderResult
from app.services.wallet_service import WalletService

__all__ = ["PaymentService", "MockPaymentProvider", "PaymentProvider", "ProviderResult"]


class PaymentService:
    def __init__(self, db: Session, provider: PaymentProvider | None = None):
        self.db = db
        self.payments = PaymentRepository(db)
        self.attempts = PaymentAttemptRepository(db)
        self.webhooks = PaymentWebhookRepository(db)
        self.provider = provider or MockPaymentProvider()
        self.commission = CommissionService()
        self.notifications = NotificationService(db)
        self.order_status = OrderStatusService(db)
        self.ledger = LedgerService(db)
        self.wallets = WalletService(db)
        self.events = EventService(db)
        self.stock_reservations = StockReservationRepository(db)
        self.analytics = AnalyticsEventService(db)
        self.escrows = EscrowService(db)

    def _latest_payment(self, order: Order) -> Payment | None:
        return self.payments.get_by_order(order.id)

    def pay(
        self,
        order: Order,
        *,
        idempotency_key: str | None = None,
        test_scenario: str | None = None,
    ) -> Payment:
        if idempotency_key:
            existing_by_key = self.payments.get_by_idempotency_key(order.buyer_id, idempotency_key)
            if existing_by_key is not None:
                return existing_by_key

        existing = self._latest_payment(order)
        if existing is not None and existing.status == PaymentStatus.PAID:
            raise PaymentAlreadyPaidError("This order has already been paid")

        payment = Payment(
            order_id=order.id,
            order_group_id=order.order_group_id,
            buyer_id=order.buyer_id,
            amount=order.total_amount,
            currency=order.currency,
            provider=PaymentProviderName.MOCK,
            payment_method=PaymentMethod.MOCK,
            idempotency_key=idempotency_key,
            status=PaymentStatus.PENDING,
        )
        self.db.add(payment)
        self.db.flush()

        self._attempt(order, payment, test_scenario=test_scenario)
        return payment

    def _attempt(self, order: Order, payment: Payment, *, test_scenario: str | None = None) -> None:
        result = self.provider.create_payment(payment, test_scenario=test_scenario)
        attempt_number = self.attempts.next_attempt_number(payment.id)
        now = datetime.now(UTC)

        if result.success and result.status == PaymentStatus.PAID:
            payment.status = PaymentStatus.PAID
            payment.provider_transaction_id = result.provider_payment_id
            payment.paid_at = now
            self._mark_paid_side_effects(order, payment)
            self.db.add(
                PaymentAttempt(
                    payment_id=payment.id,
                    attempt_number=attempt_number,
                    provider=payment.provider,
                    provider_payment_id=result.provider_payment_id,
                    amount=payment.amount,
                    currency=payment.currency,
                    status=PaymentStatus.PAID,
                )
            )
        elif result.success and result.status == PaymentStatus.PROCESSING:
            # TEST_PENDING (spec §66) — provider accepted the charge but
            # hasn't confirmed it yet; a webhook (or a future poll) is what
            # actually settles it. Order stays PENDING in the meantime.
            payment.status = PaymentStatus.PROCESSING
            payment.provider_transaction_id = result.provider_payment_id
            self.db.add(
                PaymentAttempt(
                    payment_id=payment.id,
                    attempt_number=attempt_number,
                    provider=payment.provider,
                    provider_payment_id=result.provider_payment_id,
                    amount=payment.amount,
                    currency=payment.currency,
                    status=PaymentStatus.PROCESSING,
                )
            )
        else:
            payment.status = PaymentStatus.FAILED
            payment.failed_at = now
            self.db.add(
                PaymentAttempt(
                    payment_id=payment.id,
                    attempt_number=attempt_number,
                    provider=payment.provider,
                    amount=payment.amount,
                    currency=payment.currency,
                    status=PaymentStatus.FAILED,
                    error_code="PROVIDER_DECLINED",
                    error_message="Payment provider declined the charge",
                )
            )
            self.analytics.track(
                AnalyticsEventType.PAYMENT_FAILED,
                actor_type=AnalyticsActorType.SYSTEM,
                entity_type=AnalyticsEntityType.PAYMENT,
                user_id=order.buyer.user_id,
                entity_id=payment.id,
                metadata={"error_code": "PROVIDER_DECLINED"},
            )
            self.notifications.create(
                order.buyer.user_id,
                NotificationType.PAYMENT_FAILED,
                "To'lov amalga oshmadi",
                f"{order.order_number} uchun to'lov muvaffaqiyatsiz tugadi. Qayta urinib ko'ring",
            )
            self.events.emit_user_event(
                event_type="PAYMENT_FAILED",
                user_id=order.buyer.user_id,
                payload={"order_id": str(order.id), "payment_id": str(payment.id)},
                durable=False,
            )
        self.db.flush()

    def _mark_paid_side_effects(self, order: Order, payment: Payment) -> None:
        """Everything that happens the moment a payment is confirmed PAID —
        shared by the synchronous `_attempt()` success path and
        `handle_webhook()`'s async one, so the two can never drift apart."""
        self.stock_reservations.mark_sold_for_order_items([item.id for item in order.items])
        self._record_legacy_ledger(order, payment)
        self.analytics.track(
            AnalyticsEventType.PAYMENT_SUCCESS,
            actor_type=AnalyticsActorType.SYSTEM,
            entity_type=AnalyticsEntityType.PAYMENT,
            user_id=order.buyer.user_id,
            entity_id=payment.id,
        )
        self.order_status.transition(
            order,
            OrderStatus.CONFIRMED,
            changed_by_user_id=order.buyer.user_id,
            note="Payment received",
        )
        self.notifications.create(
            order.buyer.user_id,
            NotificationType.PAYMENT_SUCCESS,
            "To'lov qabul qilindi",
            f"{order.order_number} uchun to'lov muvaffaqiyatli amalga oshirildi",
        )
        self.events.emit_user_event(
            event_type="PAYMENT_SUCCESS",
            user_id=order.buyer.user_id,
            payload={"order_id": str(order.id), "payment_id": str(payment.id)},
            durable=False,
        )
        self.notifications.create(
            order.farmer.user_id,
            NotificationType.PAYMENT_COMPLETED,
            "To'lov qabul qilindi",
            f"{order.order_number} uchun buyer to'lovni amalga oshirdi",
        )
        self._post_to_ledger(order, payment)
        self.escrows.create_for_payment(payment)

    def _record_legacy_ledger(self, order: Order, payment: Payment) -> None:
        """Phase 7's `transactions` table — unchanged since Phase 7, kept
        only for backward compatibility (see module docstring)."""
        commission = self.commission.calculate(Decimal(str(order.subtotal)))
        self.db.add_all(
            [
                Transaction(
                    payment_id=payment.id,
                    order_id=order.id,
                    user_id=order.buyer.user_id,
                    type=TransactionType.BUYER_PAYMENT,
                    amount=payment.amount,
                    currency=payment.currency,
                    description=f"Buyer payment for {order.order_number}",
                ),
                Transaction(
                    payment_id=payment.id,
                    order_id=order.id,
                    user_id=order.farmer.user_id,
                    type=TransactionType.PLATFORM_COMMISSION,
                    amount=commission,
                    currency=payment.currency,
                    description=f"Platform commission for {order.order_number}",
                ),
            ]
        )

    def _post_to_ledger(self, order: Order, payment: Payment) -> None:
        """Phase 10's double-entry ledger + wallets — the source of truth
        every new feature in this phase reads from (docs/business-logic.md
        §13). Farmer's cut lands in `pending_balance`, not `available_
        balance`, until the order actually completes (spec §23)."""
        subtotal = Decimal(str(order.subtotal))
        # Spec §38 — a farmer-scoped `CommissionRule` (category_id left
        # NULL: an order's items can span categories, so only category-
        # agnostic rules are matched here) overrides the flat platform
        # rate when one is configured. `rule.fixed_amount`/min_amount/
        # max_amount aren't applied yet — only `percentage` — a deliberate
        # MVP scope cut (clamping interacts with rounding and the two-leg
        # commission split below in ways not worth the risk this phase).
        rule = CommissionRuleRepository(self.db).find_match(
            seller_type=RecipientType.FARMER, category_id=None, on_date=datetime.now(UTC).date()
        )
        commission_service = (
            CommissionService(commission_rate=float(rule.percentage))
            if rule is not None and rule.percentage is not None
            else self.commission
        )
        commission = commission_service.calculate(subtotal)
        # Spec §42 — freeze the rate actually applied, independent of the
        # global setting or any CommissionRule that might change later.
        payment.commission_rate_snapshot = commission_service.commission_rate
        farmer_payout = subtotal - commission
        # `order.platform_fee` (Phase 7 checkout_service.py) is a *second*,
        # separate commission-rate charge added on top of what the buyer
        # owes — distinct from `commission` above, which is deducted from
        # the farmer's own payout. The buyer therefore pays subtotal +
        # delivery_fee + platform_fee, while the farmer only receives
        # subtotal - commission: the platform nets *two* commission-rate
        # amounts per order, not one. This is pre-existing Phase 7 checkout
        # behaviour this phase doesn't change (out of scope, and altering
        # `total_amount` would ripple into already-shipped checkout tests);
        # it's modeled honestly here as two separate ledger legs — rather
        # than silently folding it into one figure — specifically so this
        # ledger's own books balance against what checkout actually
        # charges (`ReconciliationService.check_order_balance`), and so the
        # discrepancy is visible in the ledger for whoever picks up the
        # follow-up fix (see the spawned task flagging this).
        buyer_service_fee = Decimal(str(order.platform_fee))

        self.ledger.record(
            type=LedgerTransactionType.BUYER_PAYMENT,
            reference_type="order",
            reference_id=order.id,
            from_account=account_for("BUYER", order.buyer_id),
            to_account=account_for("PLATFORM"),
            amount=Decimal(str(payment.amount)),
            currency=payment.currency,
            metadata={"payment_id": str(payment.id)},
        )
        for leg, amount in (("buyer_service_fee", buyer_service_fee), ("product", commission)):
            commission_entry = self.ledger.record(
                type=LedgerTransactionType.PLATFORM_COMMISSION,
                reference_type="order",
                reference_id=order.id,
                from_account=account_for("PLATFORM"),
                to_account=account_for("PLATFORM"),
                amount=amount,
                currency=payment.currency,
                metadata={"leg": leg, "payment_id": str(payment.id)},
            )
            self.wallets.credit_available(
                WalletOwnerType.PLATFORM,
                None,
                amount,
                financial_transaction_id=commission_entry.id,
                description=f"Commission ({leg}) for {order.order_number}",
            )

        farmer_entry = self.ledger.record(
            type=LedgerTransactionType.FARMER_EARNING,
            reference_type="order",
            reference_id=order.id,
            from_account=account_for("PLATFORM"),
            to_account=account_for("FARMER", order.farmer_id),
            amount=farmer_payout,
            currency=payment.currency,
            metadata={"payment_id": str(payment.id)},
        )
        self.wallets.credit_pending(
            WalletOwnerType.FARMER,
            order.farmer_id,
            farmer_payout,
            financial_transaction_id=farmer_entry.id,
            description=f"Pending earning for {order.order_number}",
        )
        self.notifications.create(
            order.farmer.user_id,
            NotificationType.EARNING_CREATED,
            "Daromad kutilmoqda",
            f"{order.order_number} uchun {farmer_payout} {payment.currency} daromad kutilmoqda",
            data={"order_id": str(order.id)},
        )
        self.events.emit_user_event(
            event_type="WALLET_UPDATED",
            user_id=order.farmer.user_id,
            payload={"reason": "EARNING_CREATED", "order_id": str(order.id)},
            durable=False,
        )

    def pay_group(
        self,
        orders: list[Order],
        *,
        idempotency_key: str | None = None,
        test_scenario: str | None = None,
    ) -> list[Payment]:
        """Pay every unpaid order in an OrderGroup in one buyer action (spec
        §22, §68: "bitta umumiy payment bo'lishi mumkin... internal: order/
        delivery/farmer earning alohida accountingga ega"). Deliberately
        still one real `Payment` row per order — each keeps its own ledger
        legs and its own idempotency behaviour — this just loops `pay()` so
        the buyer doesn't have to click "pay" once per farmer. An order
        that's already PAID is skipped rather than re-raising
        PAYMENT_ALREADY_PAID, since "pay the whole group" should succeed
        even when some orders in it were paid individually before."""
        payments: list[Payment] = []
        for order in orders:
            existing = self._latest_payment(order)
            if existing is not None and existing.status == PaymentStatus.PAID:
                payments.append(existing)
                continue
            sub_key = f"{idempotency_key}:{order.id}" if idempotency_key else None
            payments.append(self.pay(order, idempotency_key=sub_key, test_scenario=test_scenario))
        return payments

    def get_payment(self, order: Order) -> Payment:
        payment = self._latest_payment(order)
        if payment is None:
            raise PaymentNotFoundError("No payment found for this order")
        return payment

    def retry(self, order: Order) -> Payment:
        payment = self._latest_payment(order)
        if payment is None:
            raise OrderNotFoundError("No payment attempt exists for this order yet")
        if payment.status != PaymentStatus.FAILED:
            raise PaymentNotRetryableError("Only a FAILED payment can be retried")

        retry_payment = Payment(
            order_id=order.id,
            order_group_id=order.order_group_id,
            buyer_id=order.buyer_id,
            amount=order.total_amount,
            currency=order.currency,
            provider=PaymentProviderName.MOCK,
            payment_method=PaymentMethod.MOCK,
            status=PaymentStatus.PENDING,
        )
        self.db.add(retry_payment)
        self.db.flush()

        self._attempt(order, retry_payment)
        return retry_payment

    def handle_webhook(
        self,
        *,
        provider: PaymentProviderName,
        event_id: str,
        event_type: str,
        provider_payment_id: str | None,
        payload: dict,
        signature_valid: bool,
    ) -> PaymentWebhook:
        """`POST /payments/webhook/{provider}` (Phase 10 spec §11-13).
        Signature is verified by the caller (the provider-specific check
        lives in the API layer, since it's provider-specific); this method
        assumes `signature_valid` has already been computed and just
        enforces "an invalid signature never touches a Payment" plus
        webhook idempotency."""
        if not signature_valid:
            raise InvalidWebhookSignatureError("Webhook signature verification failed")

        existing = self.webhooks.get_by_provider_event(provider, event_id)
        if existing is not None:
            raise DuplicateWebhookEventError("Webhook event already processed")

        webhook = PaymentWebhook(
            provider=provider,
            event_id=event_id,
            event_type=event_type,
            provider_payment_id=provider_payment_id,
            payload=payload,
            signature_valid=signature_valid,
        )
        self.webhooks.create(webhook)

        payment = None
        if provider_payment_id:
            payment = self.db.scalars(
                select(Payment).where(Payment.provider_transaction_id == provider_payment_id)
            ).first()

        if payment is not None:
            order = OrderRepository(self.db).get(payment.order_id)
            if event_type == "PAYMENT_SUCCESS" and payment.status != PaymentStatus.PAID:
                payment.status = PaymentStatus.PAID
                payment.paid_at = datetime.now(UTC)
                if order is not None:
                    self._mark_paid_side_effects(order, payment)
            elif event_type == "PAYMENT_FAILED" and payment.status not in (
                PaymentStatus.PAID,
                PaymentStatus.FAILED,
            ):
                payment.status = PaymentStatus.FAILED
                payment.failed_at = datetime.now(UTC)
                self.analytics.track(
                    AnalyticsEventType.PAYMENT_FAILED,
                    actor_type=AnalyticsActorType.SYSTEM,
                    entity_type=AnalyticsEntityType.PAYMENT,
                    user_id=order.buyer.user_id if order is not None else None,
                    entity_id=payment.id,
                    metadata={"error_code": "WEBHOOK_FAILED"},
                )

        webhook.processed = True
        webhook.processed_at = datetime.now(UTC)
        self.db.commit()
        return webhook
