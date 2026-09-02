"""Cart -> checkout -> Order Group + per-farmer Orders (Phase 7 spec §1-14).

The whole flow runs inside one uncommitted unit of work: every validation
error is raised *before* the single `db.commit()` at the end, so any failure
leaves nothing behind — no partial order, no decremented stock, no cleared
cart (spec §12/§14). `get_db()` closes (and thus rolls back) the session on
an unhandled exception, so no explicit rollback call is needed here, matching
every other service in this codebase.
"""

import uuid
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import (
    AddressNotFoundError,
    CartEmptyError,
    DeliveryAddressRequiredError,
    DeliveryMethodNotSupportedError,
    DriverLogisticsDisabledError,
    FarmerAddressNotFoundError,
    InvalidQuantityError,
    PriceChangedError,
    ProductInactiveError,
    QuantityTooHighError,
    QuantityTooLowError,
    SellerNotApprovedError,
    SellerSuspendedError,
)
from app.models.address import Address
from app.models.buyer import BuyerProfile
from app.models.cart import CartItem
from app.models.delivery import DeliveryRequest
from app.models.enums import (
    AnalyticsActorType,
    AnalyticsEntityType,
    AnalyticsEventType,
    DeliveryMethod,
    DeliveryRequestStatus,
    FarmerStatus,
    InventoryTransactionType,
    NotificationType,
    ProductStatus,
    ProductUnit,
    VerificationStatus,
)
from app.models.farmer import SellerProfile
from app.models.order import Order, OrderItem
from app.models.order_group import OrderGroup
from app.models.product import Product
from app.models.stock_reservation import StockReservation
from app.repositories.address_repository import AddressRepository
from app.repositories.cart_repository import CartItemRepository, CartRepository
from app.repositories.farm_repository import FarmRepository
from app.repositories.order_group_repository import OrderGroupRepository
from app.repositories.order_repository import OrderRepository
from app.repositories.product_repository import ProductRepository
from app.schemas.checkout import CheckoutRequest
from app.services.analytics_event_service import AnalyticsEventService
from app.services.commission_service import CommissionService
from app.services.delivery_fee_service import DeliveryFeeService
from app.services.inventory_transaction_service import log_inventory_transaction
from app.services.invoice_service import create_invoice_for_order
from app.services.notification_service import NotificationService
from app.services.price_tier_service import calculate_unit_price
from app.services.vehicle_matching import determine_required_vehicle_type

# Rough weight-per-unit approximation for delivery cargo weight when the
# product isn't sold by mass — an MVP simplification (spec §10 explicitly
# allows "oddiy formula"), not a real logistics conversion table.
_UNIT_TO_KG = {
    ProductUnit.KG: Decimal("1"),
    ProductUnit.TON: Decimal("1000"),
    ProductUnit.LITER: Decimal("1"),
    ProductUnit.PIECE: Decimal("1"),
    ProductUnit.BOX: Decimal("5"),
    # Phase 17 spec §6 additions.
    ProductUnit.BAG: Decimal("25"),
    ProductUnit.CRATE: Decimal("15"),
}

_NEEDS_DELIVERY_ADDRESS = frozenset(
    {DeliveryMethod.FARMER_DELIVERY, DeliveryMethod.AGROSOTIB_DRIVER}
)


class CheckoutService:
    def __init__(self, db: Session):
        self.db = db
        self.carts = CartRepository(db)
        self.cart_items = CartItemRepository(db)
        self.products = ProductRepository(db)
        self.addresses = AddressRepository(db)
        self.farms = FarmRepository(db)
        self.order_groups = OrderGroupRepository(db)
        self.orders = OrderRepository(db)
        self.delivery_fee = DeliveryFeeService(db)
        self.commission = CommissionService()
        self.notifications = NotificationService(db)
        self.analytics = AnalyticsEventService(db)

    # -- validation -----------------------------------------------------

    def _validate_item(
        self,
        product: Product,
        quantity: Decimal,
        delivery_method: DeliveryMethod,
        price_snapshot: Decimal,
    ) -> None:
        if quantity <= 0:
            raise InvalidQuantityError(f"Invalid quantity for {product.name}")
        if product.status != ProductStatus.ACTIVE:
            raise ProductInactiveError(f"{product.name} is no longer available")

        farmer = product.farmer
        if farmer.verification_status != VerificationStatus.APPROVED:
            raise SellerNotApprovedError(f"{farmer.business_name} is not an approved farmer")
        if farmer.status == FarmerStatus.SUSPENDED:
            raise SellerSuspendedError(f"{farmer.business_name} is currently suspended")

        if quantity < Decimal(str(product.minimum_order_quantity)):
            raise QuantityTooLowError(f"Minimum order quantity for {product.name} not met")
        if quantity > Decimal(str(product.available_quantity)):
            raise QuantityTooHighError(
                f"Only {product.available_quantity} of {product.name} available"
            )

        if delivery_method == DeliveryMethod.PICKUP and not product.pickup_available:
            raise DeliveryMethodNotSupportedError(f"{product.name} does not support pickup")
        if delivery_method in _NEEDS_DELIVERY_ADDRESS and not product.delivery_available:
            raise DeliveryMethodNotSupportedError(f"{product.name} does not support delivery")

        current_price = calculate_unit_price(product, float(quantity))
        if current_price != price_snapshot:
            raise PriceChangedError(f"{product.name}: price changed since it was added to cart")

    def _resolve_pickup_address(self, farmer: SellerProfile, product: Product) -> Address:
        if product.farm_id and product.farm and product.farm.address_id and product.farm.address:
            return product.farm.address

        farm_with_address = self.farms.get_first_with_address(farmer.id)
        if farm_with_address is not None and farm_with_address.address is not None:
            return farm_with_address.address

        farmer_addresses = self.addresses.list_by_user(farmer.user_id)
        if farmer_addresses:
            return next((a for a in farmer_addresses if a.is_default), farmer_addresses[0])

        raise FarmerAddressNotFoundError(
            f"{farmer.business_name} has no pickup address on file — cannot fulfil this order"
        )

    def _cargo_weight_kg(self, items: list[CartItem]) -> Decimal:
        return sum(
            (Decimal(str(item.quantity)) * _UNIT_TO_KG[item.product.unit] for item in items),
            Decimal("0"),
        )

    def _generate_group_number(self) -> str:
        for _ in range(5):
            candidate = f"GRP-{uuid.uuid4().hex[:10].upper()}"
            if not self.order_groups.group_number_exists(candidate):
                return candidate
        raise RuntimeError("Could not generate a unique order group number")

    # -- checkout ---------------------------------------------------------

    def checkout(
        self, buyer: BuyerProfile, payload: CheckoutRequest, idempotency_key: str | None = None
    ) -> OrderGroup:
        # Phase 25: this is the single choke point that keeps every order
        # driver-free while DRIVER_LOGISTICS_ENABLED=false — reject the one
        # delivery method that would create a DeliveryRequest/driver dispatch
        # chain, before anything else in checkout runs. PICKUP and
        # FARMER_DELIVERY (the seller delivers it themselves) are untouched;
        # the buyer/seller marketplace flow never needs a driver.
        if (
            payload.delivery_method == DeliveryMethod.AGROSOTIB_DRIVER
            and not get_settings().driver_logistics_enabled
        ):
            raise DriverLogisticsDisabledError("Driver delivery is not available")

        if idempotency_key:
            existing = self.order_groups.get_by_idempotency_key(buyer.id, idempotency_key)
            if existing is not None:
                return existing

        cart = self.carts.get_by_buyer(buyer.id)
        cart_items = self.cart_items.list_by_cart(cart.id) if cart else []
        if not cart_items:
            raise CartEmptyError("Cart is empty")

        buyer_address: Address | None = None
        if payload.address_id is not None:
            buyer_address = self.addresses.get(payload.address_id)
            if buyer_address is None or buyer_address.user_id != buyer.user_id:
                raise AddressNotFoundError("Address not found")
        if payload.delivery_method in _NEEDS_DELIVERY_ADDRESS and buyer_address is None:
            raise DeliveryAddressRequiredError(
                "A delivery address is required for this delivery method"
            )

        # Row-lock every distinct product touched by this checkout, in a
        # fixed order, before reading any quantity/price used for validation
        # or stock decrement (spec §7).
        product_ids = sorted({item.product_id for item in cart_items})
        locked_products = {p.id: p for p in self.products.lock_for_checkout(product_ids)}

        groups: dict[uuid.UUID, list[CartItem]] = defaultdict(list)
        for item in cart_items:
            product = locked_products[item.product_id]
            self._validate_item(
                product,
                Decimal(str(item.quantity)),
                payload.delivery_method,
                Decimal(str(item.price_snapshot)),
            )
            groups[product.farmer_id].append(item)

        group_number = self._generate_group_number()
        order_group = OrderGroup(
            buyer_id=buyer.id,
            group_number=group_number,
            subtotal=Decimal("0"),
            total_amount=Decimal("0"),
            idempotency_key=idempotency_key,
        )
        self.order_groups.create(order_group)

        group_subtotal = Decimal("0")
        group_delivery_fee = Decimal("0")
        group_platform_fee = Decimal("0")

        for index, (farmer_id, farmer_items) in enumerate(groups.items()):
            first_product = locked_products[farmer_items[0].product_id]
            farmer = first_product.farmer
            pickup_address = self._resolve_pickup_address(farmer, first_product)

            order_subtotal = sum(
                (
                    Decimal(str(item.quantity))
                    * calculate_unit_price(locked_products[item.product_id], float(item.quantity))
                    for item in farmer_items
                ),
                Decimal("0"),
            )

            delivery_fee = Decimal("0")
            distance_km: float | None = None
            cargo_weight_kg: Decimal | None = None
            required_vehicle_type = None
            if payload.delivery_method == DeliveryMethod.AGROSOTIB_DRIVER:
                cargo_weight_kg = self._cargo_weight_kg(farmer_items)
                distance_km = self.addresses.distance_km(pickup_address.id, buyer_address.id) or 0.0
                required_vehicle_type = determine_required_vehicle_type(
                    float(cargo_weight_kg), get_settings()
                )
                breakdown = self.delivery_fee.calculate(
                    distance_km=distance_km,
                    cargo_weight_kg=float(cargo_weight_kg),
                    vehicle_type=required_vehicle_type,
                )
                delivery_fee = breakdown.total_price

            platform_fee = self.commission.calculate(order_subtotal)
            total_amount = order_subtotal + delivery_fee + platform_fee

            order = Order(
                order_group_id=order_group.id,
                buyer_id=buyer.id,
                farmer_id=farmer_id,
                seller_id=farmer_id,
                pickup_address_id=pickup_address.id,
                delivery_address_id=(
                    buyer_address.id if payload.delivery_method in _NEEDS_DELIVERY_ADDRESS else None
                ),
                order_number=f"{group_number}-{chr(65 + index)}",
                delivery_method=payload.delivery_method,
                subtotal=order_subtotal,
                delivery_fee=delivery_fee,
                platform_fee=platform_fee,
                total_amount=total_amount,
                buyer_note=payload.notes,
            )
            self.orders.create(order)
            create_invoice_for_order(self.db, order)

            reservation_expires_at = datetime.now(UTC) + timedelta(
                minutes=get_settings().stock_reservation_minutes
            )
            for item in farmer_items:
                product = locked_products[item.product_id]
                quantity = Decimal(str(item.quantity))
                unit_price = calculate_unit_price(product, float(quantity))
                order_item = OrderItem(
                    order_id=order.id,
                    product_id=product.id,
                    product_name_snapshot=product.name,
                    unit_price=unit_price,
                    quantity=quantity,
                    unit=product.unit,
                    total_price=quantity * unit_price,
                )
                self.db.add(order_item)
                self.db.flush()  # order_item.id needed for the reservation FK below

                # Stock reservation (spec §36-38): the quantity is decremented
                # right away — this *is* the hold — and recorded as a
                # StockReservation so PaymentService can flip it to SOLD on
                # success, or the release worker can put it back if payment
                # never comes within STOCK_RESERVATION_MINUTES.
                new_quantity = Decimal(str(product.available_quantity)) - quantity
                product.available_quantity = new_quantity
                if new_quantity <= 0:
                    product.status = ProductStatus.OUT_OF_STOCK
                self.db.add(
                    StockReservation(
                        product_id=product.id,
                        order_item_id=order_item.id,
                        quantity=quantity,
                        expires_at=reservation_expires_at,
                    )
                )
                log_inventory_transaction(
                    self.db,
                    product_id=product.id,
                    type=InventoryTransactionType.SALE,
                    quantity=-float(quantity),
                    reference_id=order_item.id,
                )

            self.analytics.track(
                AnalyticsEventType.ORDER_CREATED,
                actor_type=AnalyticsActorType.BUYER,
                entity_type=AnalyticsEntityType.ORDER,
                user_id=buyer.user_id,
                entity_id=order.id,
            )

            if payload.delivery_method == DeliveryMethod.AGROSOTIB_DRIVER:
                self.db.flush()  # order.id needed for the FK below
                delivery_request = DeliveryRequest(
                    order_id=order.id,
                    pickup_location=pickup_address.location,
                    destination_location=buyer_address.location,
                    cargo_weight_kg=cargo_weight_kg,
                    vehicle_type_required=required_vehicle_type,
                    distance_km=distance_km,
                    base_price=breakdown.base_price,
                    distance_price=breakdown.distance_price,
                    weight_price=breakdown.weight_price,
                    vehicle_fee=breakdown.vehicle_fee,
                    urgency_fee=breakdown.urgency_fee,
                    time_fee=breakdown.time_fee,
                    demand_fee=breakdown.demand_fee,
                    discount=breakdown.discount,
                    total_price=breakdown.total_price,
                    pricing_version=1,
                    status=DeliveryRequestStatus.SEARCHING,
                )
                self.db.add(delivery_request)
                self.db.flush()
                self.analytics.track(
                    AnalyticsEventType.DELIVERY_CREATED,
                    actor_type=AnalyticsActorType.SYSTEM,
                    entity_type=AnalyticsEntityType.DELIVERY,
                    user_id=buyer.user_id,
                    entity_id=delivery_request.id,
                )

            self.notifications.create(
                buyer.user_id,
                NotificationType.ORDER_CREATED,
                "Buyurtma yaratildi",
                f"{order.order_number} buyurtmangiz qabul qilindi",
            )
            self.notifications.create(
                farmer.user_id,
                NotificationType.NEW_ORDER,
                "Yangi buyurtma",
                f"Sizga {order.order_number} raqamli yangi buyurtma keldi",
            )

            group_subtotal += order_subtotal
            group_delivery_fee += delivery_fee
            group_platform_fee += platform_fee

        order_group.subtotal = group_subtotal
        order_group.delivery_fee = group_delivery_fee
        order_group.platform_fee = group_platform_fee
        order_group.total_amount = group_subtotal + group_delivery_fee + group_platform_fee

        for item in cart_items:
            self.db.delete(item)

        self.db.commit()
        self.db.refresh(order_group)
        return order_group
