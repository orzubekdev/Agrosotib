"""B2B negotiation flow (spec §83-88): Buyer -> RFQ -> Farmer -> Quote ->
Buyer Accept -> Order. Order creation on accept reuses `CheckoutService`'s
address-resolution and group-numbering helpers rather than duplicating
them — an RFQ-derived order is always single-farmer/single-item, so it
skips the cart-splitting machinery entirely, but the pickup-address
fallback chain and idempotent group numbering should never drift from
what a normal checkout does.
"""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import (
    AddressNotFoundError,
    DeliveryAddressRequiredError,
    ForbiddenError,
    ProductNotFoundError,
    QuoteNotFoundError,
    QuoteNotRespondableError,
    RfqNotFoundError,
    RfqNotRespondableError,
)
from app.models.buyer import BuyerProfile
from app.models.enums import (
    AnalyticsActorType,
    AnalyticsEntityType,
    AnalyticsEventType,
    DeliveryMethod,
    InventoryTransactionType,
    NotificationType,
    ProductStatus,
    QuoteStatus,
    RfqStatus,
)
from app.models.farmer import SellerProfile
from app.models.order import Order, OrderItem
from app.models.order_group import OrderGroup
from app.models.rfq import Quote, Rfq
from app.models.stock_reservation import StockReservation
from app.repositories.address_repository import AddressRepository
from app.repositories.product_repository import ProductRepository
from app.repositories.rfq_repository import QuoteRepository, RfqRepository
from app.schemas.rfq import QuoteAcceptRequest, QuoteCreate, RfqCreate
from app.services.analytics_event_service import AnalyticsEventService
from app.services.checkout_service import CheckoutService
from app.services.commission_service import CommissionService
from app.services.inventory_transaction_service import log_inventory_transaction
from app.services.invoice_service import create_invoice_for_order
from app.services.notification_service import NotificationService


class RfqService:
    def __init__(self, db: Session):
        self.db = db
        self.rfqs = RfqRepository(db)
        self.quotes = QuoteRepository(db)
        self.products = ProductRepository(db)
        self.addresses = AddressRepository(db)
        self.checkout = CheckoutService(db)
        self.commission = CommissionService()
        self.notifications = NotificationService(db)
        self.analytics = AnalyticsEventService(db)

    # -- buyer: RFQs ----------------------------------------------------------

    def create_rfq(self, buyer: BuyerProfile, payload: RfqCreate) -> Rfq:
        product = self.products.get(payload.product_id)
        if product is None or product.status != ProductStatus.ACTIVE:
            raise ProductNotFoundError("Product not found")
        if payload.delivery_location_id is not None:
            address = self.addresses.get(payload.delivery_location_id)
            if address is None or address.user_id != buyer.user_id:
                raise AddressNotFoundError("Address not found")

        rfq = Rfq(
            buyer_id=buyer.id,
            product_id=product.id,
            quantity=payload.quantity,
            target_price=payload.target_price,
            delivery_location_id=payload.delivery_location_id,
            required_date=payload.required_date,
            note=payload.note,
        )
        self.db.add(rfq)
        self.db.flush()
        self.notifications.create(
            product.farmer.user_id,
            NotificationType.RFQ_RECEIVED,
            "Yangi narx so'rovi",
            f"{product.name} uchun {payload.quantity} {product.unit.value} narx so'rovi keldi",
        )
        self.db.commit()
        return rfq

    def _get_owned_rfq(self, buyer: BuyerProfile, rfq_id: uuid.UUID) -> Rfq:
        rfq = self.rfqs.get(rfq_id)
        if rfq is None:
            raise RfqNotFoundError("RFQ not found")
        if rfq.buyer_id != buyer.id:
            raise ForbiddenError("You do not have access to this RFQ")
        return rfq

    def get_for_buyer(self, buyer: BuyerProfile, rfq_id: uuid.UUID) -> Rfq:
        return self._get_owned_rfq(buyer, rfq_id)

    def list_for_buyer(
        self, buyer: BuyerProfile, *, page: int, page_size: int
    ) -> tuple[list[Rfq], int]:
        return self.rfqs.list_for_buyer_paginated(buyer.id, page=page, page_size=page_size)

    def cancel_rfq(self, buyer: BuyerProfile, rfq_id: uuid.UUID) -> Rfq:
        rfq = self._get_owned_rfq(buyer, rfq_id)
        if rfq.status not in (RfqStatus.OPEN, RfqStatus.QUOTED):
            raise RfqNotRespondableError(f"Cannot cancel an RFQ already {rfq.status}")
        rfq.status = RfqStatus.CANCELLED
        for quote in self.quotes.list_for_rfq(rfq.id):
            if quote.status == QuoteStatus.PENDING:
                quote.status = QuoteStatus.CANCELLED
        self.db.commit()
        return rfq

    # -- farmer: quotes ---------------------------------------------------------

    def list_open_for_farmer(
        self, farmer: SellerProfile, *, page: int, page_size: int
    ) -> tuple[list[Rfq], int]:
        return self.rfqs.list_open_for_farmer_paginated(farmer.id, page=page, page_size=page_size)

    def create_quote(self, farmer: SellerProfile, rfq_id: uuid.UUID, payload: QuoteCreate) -> Quote:
        rfq = self.rfqs.get(rfq_id)
        if rfq is None:
            raise RfqNotFoundError("RFQ not found")
        product = self.products.get(rfq.product_id)
        if product is None or product.farmer_id != farmer.id:
            raise ForbiddenError("You do not have access to this RFQ")
        if rfq.status not in (RfqStatus.OPEN, RfqStatus.QUOTED):
            raise RfqNotRespondableError(f"Cannot quote an RFQ already {rfq.status}")
        if self.quotes.has_pending_quote(rfq_id, farmer.id):
            raise RfqNotRespondableError("You already have a pending quote on this RFQ")

        quote = Quote(
            rfq_id=rfq.id,
            farmer_id=farmer.id,
            price=payload.price,
            delivery_fee=payload.delivery_fee,
            valid_until=payload.valid_until,
            note=payload.note,
        )
        self.db.add(quote)
        rfq.status = RfqStatus.QUOTED
        self.notifications.create(
            rfq.buyer.user_id,
            NotificationType.QUOTE_RECEIVED,
            "Yangi taklif",
            f"{product.name} uchun narx taklifi keldi",
        )
        self.db.commit()
        self.db.refresh(quote)
        return quote

    def list_quotes_for_rfq(self, buyer: BuyerProfile, rfq_id: uuid.UUID) -> list[Quote]:
        self._get_owned_rfq(buyer, rfq_id)
        return self.quotes.list_for_rfq(rfq_id)

    # -- buyer: accept/reject -----------------------------------------------

    def _get_owned_quote(self, buyer: BuyerProfile, quote_id: uuid.UUID) -> Quote:
        quote = self.quotes.get(quote_id)
        if quote is None:
            raise QuoteNotFoundError("Quote not found")
        if quote.rfq.buyer_id != buyer.id:
            raise ForbiddenError("You do not have access to this quote")
        return quote

    def reject_quote(self, buyer: BuyerProfile, quote_id: uuid.UUID) -> Quote:
        quote = self._get_owned_quote(buyer, quote_id)
        if quote.status != QuoteStatus.PENDING:
            raise QuoteNotRespondableError(f"Quote is {quote.status}, not PENDING")
        quote.status = QuoteStatus.REJECTED
        self.db.commit()
        return quote

    def accept_quote(
        self, buyer: BuyerProfile, quote_id: uuid.UUID, payload: QuoteAcceptRequest
    ) -> Order:
        quote = self._get_owned_quote(buyer, quote_id)
        if quote.status != QuoteStatus.PENDING:
            raise QuoteNotRespondableError(f"Quote is {quote.status}, not PENDING")
        if quote.valid_until is not None and datetime.now(UTC) > quote.valid_until:
            quote.status = QuoteStatus.EXPIRED
            self.db.commit()
            raise QuoteNotRespondableError("Quote has expired")

        rfq = quote.rfq
        product = self.checkout.products.lock_for_checkout([rfq.product_id])[0]
        farmer = product.farmer
        quantity = Decimal(str(rfq.quantity))
        if quantity > Decimal(str(product.available_quantity)):
            raise QuoteNotRespondableError(f"Only {product.available_quantity} available now")

        needs_delivery = quote.delivery_fee is not None
        delivery_address = None
        if needs_delivery:
            address_id = payload.delivery_address_id or rfq.delivery_location_id
            if address_id is None:
                raise DeliveryAddressRequiredError("A delivery address is required")
            delivery_address = self.addresses.get(address_id)
            if delivery_address is None or delivery_address.user_id != buyer.user_id:
                raise AddressNotFoundError("Address not found")

        pickup_address = self.checkout._resolve_pickup_address(farmer, product)

        unit_price = Decimal(str(quote.price))
        delivery_fee = Decimal(str(quote.delivery_fee)) if quote.delivery_fee else Decimal("0")
        subtotal = quantity * unit_price
        platform_fee = self.commission.calculate(subtotal)
        total_amount = subtotal + delivery_fee + platform_fee

        group_number = self.checkout._generate_group_number()
        order_group = OrderGroup(
            buyer_id=buyer.id,
            group_number=group_number,
            subtotal=subtotal,
            total_amount=total_amount,
        )
        self.db.add(order_group)
        self.db.flush()

        order = Order(
            order_group_id=order_group.id,
            buyer_id=buyer.id,
            farmer_id=farmer.id,
            seller_id=farmer.id,
            pickup_address_id=pickup_address.id,
            delivery_address_id=delivery_address.id if delivery_address else None,
            order_number=f"{group_number}-A",
            delivery_method=(
                DeliveryMethod.FARMER_DELIVERY if needs_delivery else DeliveryMethod.PICKUP
            ),
            subtotal=subtotal,
            delivery_fee=delivery_fee,
            platform_fee=platform_fee,
            total_amount=total_amount,
        )
        self.db.add(order)
        self.db.flush()
        create_invoice_for_order(self.db, order)

        order_item = OrderItem(
            order_id=order.id,
            product_id=product.id,
            product_name_snapshot=product.name,
            unit_price=unit_price,
            quantity=quantity,
            unit=product.unit,
            total_price=subtotal,
        )
        self.db.add(order_item)
        self.db.flush()

        product.available_quantity = Decimal(str(product.available_quantity)) - quantity
        if product.available_quantity <= 0:
            product.status = ProductStatus.OUT_OF_STOCK
        self.db.add(
            StockReservation(
                product_id=product.id,
                order_item_id=order_item.id,
                quantity=quantity,
                expires_at=datetime.now(UTC)
                + timedelta(minutes=get_settings().stock_reservation_minutes),
            )
        )
        log_inventory_transaction(
            self.db,
            product_id=product.id,
            type=InventoryTransactionType.SALE,
            quantity=-float(quantity),
            reference_id=order_item.id,
        )

        quote.status = QuoteStatus.ACCEPTED
        rfq.status = RfqStatus.ACCEPTED
        for other in self.quotes.list_for_rfq(rfq.id):
            if other.id != quote.id and other.status == QuoteStatus.PENDING:
                other.status = QuoteStatus.CANCELLED

        self.analytics.track(
            AnalyticsEventType.ORDER_CREATED,
            actor_type=AnalyticsActorType.BUYER,
            entity_type=AnalyticsEntityType.ORDER,
            user_id=buyer.user_id,
            entity_id=order.id,
        )
        self.notifications.create(
            farmer.user_id,
            NotificationType.QUOTE_ACCEPTED,
            "Taklif qabul qilindi",
            f"{order.order_number} — sizning taklifingiz qabul qilindi",
        )
        self.db.commit()
        self.db.refresh(order)
        return order
