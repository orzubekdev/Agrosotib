"""Buyer/farmer order reads + the farmer accept/reject/preparing/ready
actions and the buyer cancellation action (Phase 7 spec §15-22). Every
status change goes through OrderStatusService.transition() — this service
never sets `order.status` directly.

Response schemas are built here, not in the router (same convention as
ProductSearchService) — `BuyerOrderRead`/`FarmerOrderRead`/`OrderGroupRead`
are plain BaseModels (not ORMBase) because they reshape/omit fields for
privacy (spec §24-25), so FastAPI can't auto-convert them from an ORM object.
"""

import hashlib
import secrets
import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import (
    DeliverySearchNotFailedError,
    InvalidCancellationError,
    InvalidOrderTransitionError,
    InvalidPickupCodeError,
    OrderGroupNotFoundError,
    OrderNotFoundError,
    PickupCodeAttemptsExceededError,
    PickupCodeNotIssuedError,
)
from app.models.buyer import BuyerProfile
from app.models.enums import (
    CancellationReason,
    DeliveryMethod,
    DeliveryRequestStatus,
    NotificationType,
    OrderGroupStatus,
    OrderStatus,
    ProductStatus,
    RefundReason,
)
from app.models.farmer import SellerProfile
from app.models.order import Order
from app.models.order_group import OrderGroup
from app.repositories.delivery_repository import DeliveryRequestRepository
from app.repositories.order_group_repository import OrderGroupRepository
from app.repositories.order_repository import OrderRepository
from app.repositories.stock_reservation_repository import StockReservationRepository
from app.schemas.address import AddressRead
from app.schemas.order import (
    BuyerOrderListItem,
    BuyerOrderRead,
    BuyerSummary,
    FarmerOrderListItem,
    FarmerOrderRead,
    OrderCancelRequest,
    OrderGroupOrderSummary,
    OrderGroupRead,
    OrderItemRead,
    OrderRejectRequest,
    OrderStatusHistoryRead,
)
from app.schemas.pagination import Page
from app.schemas.product import FarmerSummary
from app.services.driver_matching_service import DriverMatchingService
from app.services.notification_service import NotificationService
from app.services.order_status_service import OrderStatusService
from app.services.refund_service import RefundService
from app.services.stock_alert_service import StockAlertService

# Buyer-initiated cancellation is only allowed from these three statuses —
# everything else "default rejects" (spec §22).
_BUYER_CANCELLABLE = frozenset(
    {OrderStatus.PENDING, OrderStatus.CONFIRMED, OrderStatus.FARMER_ACCEPTED}
)


def _farmer_summary(farmer) -> FarmerSummary:
    return FarmerSummary(
        id=farmer.id,
        business_name=farmer.business_name,
        rating=float(farmer.rating),
        verification_status=farmer.verification_status,
    )


def _buyer_summary(buyer) -> BuyerSummary:
    return BuyerSummary(id=buyer.id, company_name=buyer.company_name)


def _to_buyer_order_read(order: Order) -> BuyerOrderRead:
    return BuyerOrderRead(
        id=order.id,
        order_group_id=order.order_group_id,
        order_number=order.order_number,
        status=order.status,
        farmer=_farmer_summary(order.farmer),
        items=[OrderItemRead.model_validate(i) for i in order.items],
        subtotal=float(order.subtotal),
        delivery_fee=float(order.delivery_fee),
        platform_fee=float(order.platform_fee),
        total_amount=float(order.total_amount),
        currency=order.currency,
        delivery_method=order.delivery_method,
        pickup_address=AddressRead.model_validate(order.pickup_address),
        delivery_address=(
            AddressRead.model_validate(order.delivery_address) if order.delivery_address else None
        ),
        buyer_note=order.buyer_note,
        cancellation_reason=order.cancellation_reason,
        status_history=[OrderStatusHistoryRead.model_validate(h) for h in order.status_history],
        created_at=order.created_at,
        confirmed_at=order.confirmed_at,
        cancelled_at=order.cancelled_at,
        completed_at=order.completed_at,
    )


def _to_buyer_list_item(order: Order) -> BuyerOrderListItem:
    return BuyerOrderListItem(
        id=order.id,
        order_group_id=order.order_group_id,
        order_number=order.order_number,
        status=order.status,
        farmer=_farmer_summary(order.farmer),
        items_count=len(order.items),
        total_amount=float(order.total_amount),
        currency=order.currency,
        delivery_method=order.delivery_method,
        created_at=order.created_at,
    )


def _to_farmer_order_read(order: Order) -> FarmerOrderRead:
    return FarmerOrderRead(
        id=order.id,
        order_group_id=order.order_group_id,
        order_number=order.order_number,
        status=order.status,
        buyer=_buyer_summary(order.buyer),
        items=[OrderItemRead.model_validate(i) for i in order.items],
        subtotal=float(order.subtotal),
        delivery_fee=float(order.delivery_fee),
        platform_fee=float(order.platform_fee),
        total_amount=float(order.total_amount),
        currency=order.currency,
        delivery_method=order.delivery_method,
        delivery_address=(
            AddressRead.model_validate(order.delivery_address) if order.delivery_address else None
        ),
        buyer_note=order.buyer_note,
        farmer_note=order.farmer_note,
        cancellation_reason=order.cancellation_reason,
        status_history=[OrderStatusHistoryRead.model_validate(h) for h in order.status_history],
        created_at=order.created_at,
        confirmed_at=order.confirmed_at,
        cancelled_at=order.cancelled_at,
        completed_at=order.completed_at,
    )


def _to_farmer_list_item(order: Order) -> FarmerOrderListItem:
    return FarmerOrderListItem(
        id=order.id,
        order_group_id=order.order_group_id,
        order_number=order.order_number,
        status=order.status,
        buyer=_buyer_summary(order.buyer),
        items_count=len(order.items),
        total_amount=float(order.total_amount),
        currency=order.currency,
        delivery_method=order.delivery_method,
        created_at=order.created_at,
    )


def _to_order_group_read(group: OrderGroup) -> OrderGroupRead:
    return OrderGroupRead(
        id=group.id,
        group_number=group.group_number,
        status=group.status,
        subtotal=float(group.subtotal),
        delivery_fee=float(group.delivery_fee),
        platform_fee=float(group.platform_fee),
        total_amount=float(group.total_amount),
        currency=group.currency,
        orders=[
            OrderGroupOrderSummary(
                id=o.id,
                order_number=o.order_number,
                farmer=_farmer_summary(o.farmer),
                status=o.status,
                total_amount=float(o.total_amount),
            )
            for o in group.orders
        ],
        created_at=group.created_at,
        updated_at=group.updated_at,
    )


def _hash_pickup_code(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()


class OrderService:
    def __init__(self, db: Session):
        self.db = db
        self.settings = get_settings()
        self.orders = OrderRepository(db)
        self.order_groups = OrderGroupRepository(db)
        self.order_status = OrderStatusService(db)
        self.notifications = NotificationService(db)
        self.stock_reservations = StockReservationRepository(db)
        self.stock_alerts = StockAlertService(db)
        self.delivery_requests = DeliveryRequestRepository(db)

    # -- internal (ORM) lookups -----------------------------------------

    def get_owned_buyer_order(self, buyer: BuyerProfile, order_id: uuid.UUID) -> Order:
        order = self.orders.get_owned_by_buyer(order_id, buyer.id)
        if order is None:
            raise OrderNotFoundError("Order not found")
        return order

    def get_owned_farmer_order(self, farmer: SellerProfile, order_id: uuid.UUID) -> Order:
        order = self.orders.get_owned_by_farmer(order_id, farmer.id)
        if order is None:
            raise OrderNotFoundError("Order not found")
        return order

    # -- buyer reads ------------------------------------------------------

    def get_buyer_order(self, buyer: BuyerProfile, order_id: uuid.UUID) -> BuyerOrderRead:
        return _to_buyer_order_read(self.get_owned_buyer_order(buyer, order_id))

    def list_buyer_orders(
        self,
        buyer: BuyerProfile,
        *,
        status: OrderStatus | None,
        date_from: date | None,
        date_to: date | None,
        farmer_id: uuid.UUID | None,
        page: int,
        page_size: int,
    ) -> Page[BuyerOrderListItem]:
        items, total = self.orders.list_for_buyer_paginated(
            buyer.id,
            status=status,
            date_from=date_from,
            date_to=date_to,
            farmer_id=farmer_id,
            page=page,
            page_size=page_size,
        )
        return Page.of(
            [_to_buyer_list_item(o) for o in items], page=page, page_size=page_size, total=total
        )

    def get_buyer_order_group(self, buyer: BuyerProfile, group_id: uuid.UUID) -> OrderGroupRead:
        group = self.order_groups.get_owned(group_id, buyer.id)
        if group is None:
            raise OrderGroupNotFoundError("Order group not found")
        return _to_order_group_read(group)

    def list_buyer_order_groups(
        self,
        buyer: BuyerProfile,
        *,
        status: OrderGroupStatus | None,
        date_from: date | None,
        date_to: date | None,
        page: int,
        page_size: int,
    ) -> Page[OrderGroupRead]:
        items, total = self.order_groups.list_by_buyer_paginated(
            buyer.id,
            status=status,
            date_from=date_from,
            date_to=date_to,
            page=page,
            page_size=page_size,
        )
        return Page.of(
            [_to_order_group_read(g) for g in items], page=page, page_size=page_size, total=total
        )

    # -- farmer reads -----------------------------------------------------

    def get_farmer_order(self, farmer: SellerProfile, order_id: uuid.UUID) -> FarmerOrderRead:
        return _to_farmer_order_read(self.get_owned_farmer_order(farmer, order_id))

    def list_farmer_orders(
        self,
        farmer: SellerProfile,
        *,
        status: OrderStatus | None,
        date_from: date | None,
        date_to: date | None,
        page: int,
        page_size: int,
    ) -> Page[FarmerOrderListItem]:
        items, total = self.orders.list_for_farmer_paginated(
            farmer.id,
            status=status,
            date_from=date_from,
            date_to=date_to,
            page=page,
            page_size=page_size,
        )
        return Page.of(
            [_to_farmer_list_item(o) for o in items], page=page, page_size=page_size, total=total
        )

    # -- stock restoration --------------------------------------------------

    def _restock(self, order: Order) -> None:
        """Reverses the checkout-time decrement (spec §18 — "Stock
        reservation bo'lsa qaytarilsin"). A product that was flipped to
        OUT_OF_STOCK by this order's decrement is reactivated; a product the
        farmer deliberately deactivated in the meantime is left alone. Also
        closes out each item's StockReservation (Phase 12 spec §36-38) so the
        expiry worker never double-releases an already-cancelled order."""
        self.stock_reservations.mark_released_for_order_items([item.id for item in order.items])
        for item in order.items:
            product = item.product
            if product is None:
                continue
            product.available_quantity = Decimal(str(product.available_quantity)) + Decimal(
                str(item.quantity)
            )
            if product.status == ProductStatus.OUT_OF_STOCK and product.available_quantity > 0:
                product.status = ProductStatus.ACTIVE
                self.stock_alerts.notify_back_in_stock(product.id, product.name)

    # -- buyer cancellation -------------------------------------------------

    def _delivery_search_failed(self, order: Order) -> bool:
        """Phase 13 spec §67-68 — a DRIVER_SEARCHING order whose dispatch has
        permanently given up (release_stale_delivery_job already marked the
        delivery request FAILED) is a special-cased cancellable state: the
        buyer couldn't have cancelled it any earlier (DRIVER_SEARCHING isn't
        in `_BUYER_CANCELLABLE`), and there's now nothing left to wait for."""
        if order.status != OrderStatus.DRIVER_SEARCHING:
            return False
        delivery_request = self.delivery_requests.get_by_order(order.id)
        return (
            delivery_request is not None and delivery_request.status == DeliveryRequestStatus.FAILED
        )

    def cancel_order(
        self, buyer: BuyerProfile, order_id: uuid.UUID, payload: OrderCancelRequest
    ) -> BuyerOrderRead:
        order = self.get_owned_buyer_order(buyer, order_id)
        if order.status not in _BUYER_CANCELLABLE and not self._delivery_search_failed(order):
            raise InvalidCancellationError(f"Cannot cancel an order in {order.status} status")

        order.cancellation_reason = payload.reason
        self.order_status.transition(
            order, OrderStatus.CANCELLED, changed_by_user_id=buyer.user_id, note=payload.note
        )
        self._restock(order)
        self.order_status.recompute_group_status(order.order_group)
        self.notifications.create(
            order.farmer.user_id,
            NotificationType.ORDER_CANCELLED,
            "Buyurtma bekor qilindi",
            f"{order.order_number} xaridor tomonidan bekor qilindi",
        )
        self.db.commit()

        # If this order was already paid, cancelling it doesn't refund the
        # buyer by itself — that's a separate, admin-approval-gated step
        # (Phase 10 spec §32-33). Auto-opening a REFUND_PENDING request here
        # (rather than requiring the buyer to ask twice) still respects
        # that gate — it only ever *requests*, never processes, a refund.
        RefundService(self.db).auto_request_full_refund(order, reason=RefundReason.BUYER_REQUEST)

        return _to_buyer_order_read(self.get_owned_buyer_order(buyer, order_id))

    def retry_driver_search(self, buyer: BuyerProfile, order_id: uuid.UUID) -> BuyerOrderRead:
        """The other half of spec §67-68's no-driver-found flow — instead of
        cancelling, the buyer can ask dispatch to try again. Resets the
        request back to SEARCHING with a clean search_attempts counter and
        immediately kicks off a fresh matching round."""
        order = self.get_owned_buyer_order(buyer, order_id)
        if order.status != OrderStatus.DRIVER_SEARCHING:
            raise DeliverySearchNotFailedError("This order is not waiting on driver search")
        delivery_request = self.delivery_requests.get_by_order(order.id)
        if delivery_request is None or delivery_request.status != DeliveryRequestStatus.FAILED:
            raise DeliverySearchNotFailedError("Driver search for this order hasn't failed")

        delivery_request.status = DeliveryRequestStatus.SEARCHING
        delivery_request.search_attempts = 0
        self.db.commit()

        DriverMatchingService(self.db).find_and_offer(delivery_request)
        return _to_buyer_order_read(self.get_owned_buyer_order(buyer, order_id))

    # -- admin (Phase 11 spec §19-21) ----------------------------------------

    def admin_get_order(self, order_id: uuid.UUID) -> Order:
        order = self.orders.get_with_detail(order_id)
        if order is None:
            raise OrderNotFoundError("Order not found")
        return order

    def admin_list_orders(self, **filters) -> tuple[list[Order], int]:
        return self.orders.list_admin_paginated(**filters)

    def admin_cancel_order(
        self, admin_user_id: uuid.UUID, order_id: uuid.UUID, *, note: str | None
    ) -> Order:
        """Same reachable-from set as buyer cancellation (spec §22) — the
        order status graph itself has no CANCELLED edge from anything past
        FARMER_ACCEPTED, so this isn't a separate, looser rule, just the
        admin-initiated path through the same one."""
        order = self.admin_get_order(order_id)
        if order.status not in _BUYER_CANCELLABLE:
            raise InvalidCancellationError(f"Cannot cancel an order in {order.status} status")

        order.cancellation_reason = CancellationReason.OTHER
        self.order_status.transition(
            order, OrderStatus.CANCELLED, changed_by_user_id=admin_user_id, note=note
        )
        self._restock(order)
        self.order_status.recompute_group_status(order.order_group)
        self.notifications.create(
            order.buyer.user_id,
            NotificationType.ORDER_CANCELLED,
            "Buyurtma bekor qilindi",
            f"{order.order_number} admin tomonidan bekor qilindi",
        )
        self.notifications.create(
            order.farmer.user_id,
            NotificationType.ORDER_CANCELLED,
            "Buyurtma bekor qilindi",
            f"{order.order_number} admin tomonidan bekor qilindi",
        )
        self.db.commit()

        RefundService(self.db).auto_request_full_refund(order, reason=RefundReason.ADMIN_ADJUSTMENT)
        return self.admin_get_order(order_id)

    # -- farmer actions -----------------------------------------------------

    def accept_order(self, farmer: SellerProfile, order_id: uuid.UUID) -> FarmerOrderRead:
        order = self.get_owned_farmer_order(farmer, order_id)
        self.order_status.transition(
            order, OrderStatus.FARMER_ACCEPTED, changed_by_user_id=farmer.user_id
        )
        self.order_status.recompute_group_status(order.order_group)
        self.notifications.create(
            order.buyer.user_id,
            NotificationType.FARMER_ACCEPTED,
            "Buyurtma qabul qilindi",
            f"Fermer {order.order_number} buyurtmangizni qabul qildi",
        )
        self.db.commit()
        return _to_farmer_order_read(self.get_owned_farmer_order(farmer, order_id))

    def reject_order(
        self, farmer: SellerProfile, order_id: uuid.UUID, payload: OrderRejectRequest
    ) -> FarmerOrderRead:
        order = self.get_owned_farmer_order(farmer, order_id)
        if order.status != OrderStatus.PENDING:
            raise InvalidOrderTransitionError("Only a PENDING order can be rejected")

        order.cancellation_reason = payload.reason
        self.order_status.transition(
            order, OrderStatus.CANCELLED, changed_by_user_id=farmer.user_id, note=payload.note
        )
        self._restock(order)
        self.order_status.recompute_group_status(order.order_group)
        self.notifications.create(
            order.buyer.user_id,
            NotificationType.ORDER_CANCELLED,
            "Buyurtma rad etildi",
            f"Fermer {order.order_number} buyurtmangizni rad etdi",
        )
        self.db.commit()
        return _to_farmer_order_read(self.get_owned_farmer_order(farmer, order_id))

    def mark_preparing(self, farmer: SellerProfile, order_id: uuid.UUID) -> FarmerOrderRead:
        order = self.get_owned_farmer_order(farmer, order_id)
        self.order_status.transition(
            order, OrderStatus.PREPARING, changed_by_user_id=farmer.user_id
        )
        self.order_status.recompute_group_status(order.order_group)
        self.db.commit()
        return _to_farmer_order_read(self.get_owned_farmer_order(farmer, order_id))

    def mark_ready(self, farmer: SellerProfile, order_id: uuid.UUID) -> FarmerOrderRead:
        order = self.get_owned_farmer_order(farmer, order_id)
        self.order_status.transition(
            order, OrderStatus.READY_FOR_PICKUP, changed_by_user_id=farmer.user_id
        )

        if order.delivery_method == DeliveryMethod.PICKUP:
            # Pickup confirmation code (spec §69-70) — mirrors the driver
            # delivery_code pattern (delivery_service.py): only the hash is
            # persisted, the plaintext goes out once in this notification's
            # `data`, and the buyer shows it to the farmer in person.
            code = "".join(
                secrets.choice("0123456789") for _ in range(self.settings.pickup_code_length)
            )
            order.pickup_code_hash = _hash_pickup_code(code)
            order.pickup_code_expires_at = datetime.now(UTC) + timedelta(
                minutes=self.settings.pickup_code_expire_minutes
            )
            order.pickup_code_attempts = 0
            self.notifications.create(
                order.buyer.user_id,
                NotificationType.ORDER_READY,
                "Buyurtma tayyor",
                f"{order.order_number} olib ketishga tayyor. Olib ketish kodi: {code}",
                data={"pickup_code": code, "order_id": str(order.id)},
            )
        elif (
            order.delivery_method == DeliveryMethod.AGROSOTIB_DRIVER
            and self.settings.driver_logistics_enabled
        ):
            self.order_status.transition(
                order,
                OrderStatus.DRIVER_SEARCHING,
                changed_by_user_id=farmer.user_id,
                note="Driver search started",
            )
            self.notifications.create(
                order.buyer.user_id,
                NotificationType.DRIVER_SEARCHING,
                "Haydovchi qidirilmoqda",
                f"{order.order_number} uchun haydovchi qidirilmoqda",
            )
        # Phase 25: checkout already blocks new AGROSOTIB_DRIVER orders while
        # the flag is off, so the only way to land here is a pre-existing
        # order from before the flag was disabled — it just stays at
        # READY_FOR_PICKUP (no DRIVER_SEARCHING transition, no dispatch)
        # rather than kicking off a live driver search.

        self.order_status.recompute_group_status(order.order_group)
        self.db.commit()

        if (
            order.delivery_method == DeliveryMethod.AGROSOTIB_DRIVER
            and order.delivery_request
            and self.settings.driver_logistics_enabled
        ):
            # Matching engine (Phase 8) — finds + offers to eligible nearby
            # drivers. Runs after the commit above so the DRIVER_SEARCHING
            # state is durable even if matching finds nobody (spec §49).
            DriverMatchingService(self.db).find_and_offer(order.delivery_request)

        return _to_farmer_order_read(self.get_owned_farmer_order(farmer, order_id))

    def complete_pickup(
        self, farmer: SellerProfile, order_id: uuid.UUID, *, pickup_code: str
    ) -> FarmerOrderRead:
        """Farmer confirms the buyer physically collected the order (spec
        §69-70) — mirrors DeliveryService.complete()'s code-check shape.
        Reaching COMPLETED directly (no separate DELIVERED step, there's no
        driver leg) triggers the farmer payout release exactly like the
        driver-delivery path, via OrderStatusService.transition() itself."""
        order = self.get_owned_farmer_order(farmer, order_id)
        if order.delivery_method != DeliveryMethod.PICKUP:
            raise PickupCodeNotIssuedError("This order is not a pickup order")
        if order.status != OrderStatus.READY_FOR_PICKUP:
            raise InvalidOrderTransitionError(f"Cannot complete pickup from {order.status}")
        if order.pickup_code_hash is None:
            raise PickupCodeNotIssuedError("No pickup code has been issued for this order")

        if order.pickup_code_attempts >= self.settings.pickup_code_max_attempts:
            raise PickupCodeAttemptsExceededError("Too many incorrect code attempts")
        if (
            order.pickup_code_expires_at is not None
            and datetime.now(UTC) > order.pickup_code_expires_at
        ):
            raise InvalidPickupCodeError("Pickup code has expired")
        if _hash_pickup_code(pickup_code) != order.pickup_code_hash:
            order.pickup_code_attempts += 1
            self.db.commit()
            raise InvalidPickupCodeError("Incorrect pickup code")

        self.order_status.transition(
            order, OrderStatus.COMPLETED, changed_by_user_id=farmer.user_id
        )
        self.order_status.recompute_group_status(order.order_group)
        self.notifications.create(
            order.buyer.user_id,
            NotificationType.ORDER_COMPLETED,
            "Buyurtma yakunlandi",
            f"{order.order_number} muvaffaqiyatli olib ketildi",
        )
        self.db.commit()
        return _to_farmer_order_read(self.get_owned_farmer_order(farmer, order_id))
