"""Farmer dashboard statistics — computed live from products/orders/
transactions, never hardcoded (Phase 4 spec §14-15). DB required."""

import uuid
from decimal import Decimal

from app.models.enums import DeliveryMethod, OrderStatus, ProductStatus, TransactionType
from app.models.order import Order
from app.models.payment import Transaction
from app.services.farmer_service import SellerService
from tests.factories import make_address, make_buyer, make_farm, make_farmer, make_product


def _make_order(db, buyer, farmer, address, *, status: OrderStatus, subtotal: Decimal) -> Order:
    order = Order(
        buyer_id=buyer.id,
        farmer_id=farmer.id,
        seller_id=farmer.id,
        pickup_address_id=address.id,
        order_number=f"ORD-{uuid.uuid4().hex[:10].upper()}",
        delivery_method=DeliveryMethod.PICKUP,
        status=status,
        subtotal=subtotal,
        total_amount=subtotal,
    )
    db.add(order)
    db.flush()
    return order


def test_dashboard_starts_at_zero_for_a_brand_new_farmer(db):
    farmer = make_farmer(db)
    service = SellerService(db)

    dashboard = service.get_dashboard(farmer)

    assert dashboard.total_products == 0
    assert dashboard.active_products == 0
    assert dashboard.total_orders == 0
    assert dashboard.pending_orders == 0
    assert dashboard.completed_orders == 0
    assert dashboard.total_sales == 0
    assert dashboard.current_balance == 0
    assert dashboard.rating == 0


def test_dashboard_counts_products_by_status(db):
    farmer = make_farmer(db)
    make_product(db, farmer, status=ProductStatus.ACTIVE)
    make_product(db, farmer, status=ProductStatus.ACTIVE)
    make_product(db, farmer, status=ProductStatus.DRAFT)
    service = SellerService(db)

    dashboard = service.get_dashboard(farmer)

    assert dashboard.total_products == 3
    assert dashboard.active_products == 2


def test_dashboard_counts_orders_by_status(db):
    farmer = make_farmer(db)
    buyer = make_buyer(db)
    address = make_address(db)
    _make_order(db, buyer, farmer, address, status=OrderStatus.PENDING, subtotal=Decimal("10000"))
    _make_order(
        db, buyer, farmer, address, status=OrderStatus.IN_TRANSIT, subtotal=Decimal("20000")
    )
    _make_order(db, buyer, farmer, address, status=OrderStatus.COMPLETED, subtotal=Decimal("30000"))
    _make_order(db, buyer, farmer, address, status=OrderStatus.CANCELLED, subtotal=Decimal("5000"))
    service = SellerService(db)

    dashboard = service.get_dashboard(farmer)

    assert dashboard.total_orders == 4
    assert dashboard.pending_orders == 2  # PENDING + IN_TRANSIT (not terminal)
    assert dashboard.completed_orders == 1
    assert dashboard.total_sales == 30000.0  # only COMPLETED counts toward sales


def test_dashboard_current_balance_from_ledger(db):
    farmer = make_farmer(db)
    buyer = make_buyer(db)
    address = make_address(db)
    order = _make_order(
        db, buyer, farmer, address, status=OrderStatus.COMPLETED, subtotal=Decimal("100000")
    )
    db.add(
        Transaction(
            order_id=order.id,
            user_id=farmer.user_id,
            type=TransactionType.FARMER_PAYOUT,
            amount=Decimal("93000"),
        )
    )
    db.add(
        Transaction(
            order_id=order.id,
            user_id=farmer.user_id,
            type=TransactionType.REFUND,
            amount=Decimal("3000"),
        )
    )
    db.flush()
    service = SellerService(db)

    dashboard = service.get_dashboard(farmer)

    assert dashboard.current_balance == 90000.0  # 93000 payout - 3000 refund


def test_dashboard_does_not_leak_other_farmers_data(db):
    farmer_a = make_farmer(db)
    farmer_b = make_farmer(db)
    make_product(db, farmer_a, status=ProductStatus.ACTIVE)
    make_product(db, farmer_b, status=ProductStatus.ACTIVE)
    make_product(db, farmer_b, status=ProductStatus.ACTIVE)
    service = SellerService(db)

    dashboard_a = service.get_dashboard(farmer_a)

    assert dashboard_a.total_products == 1


def test_profile_completion_percentage_increases_with_each_field(db):
    farmer = make_farmer(db, business_name="X", description=None)
    service = SellerService(db)

    empty_score = service.get_dashboard(farmer).profile_completion_percentage

    farmer.description = "Now has a description"
    db.flush()
    with_description = service.get_dashboard(farmer).profile_completion_percentage
    assert with_description > empty_score

    address = make_address(db)
    make_farm(db, farmer, address=address)
    with_farm_and_address = service.get_dashboard(farmer).profile_completion_percentage
    assert with_farm_and_address == 100
