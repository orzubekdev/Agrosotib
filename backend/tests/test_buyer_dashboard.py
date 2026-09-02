"""Buyer dashboard statistics — computed live from orders/favorites/
addresses, never hardcoded (Phase 5 spec §13-14). DB required."""

import uuid
from decimal import Decimal

from app.models.enums import DeliveryMethod, OrderStatus
from app.models.order import Order
from app.schemas.address import AddressCreate
from app.services.address_service import AddressService
from app.services.buyer_service import BuyerService
from app.services.favorite_service import FavoriteService
from tests.factories import make_address, make_buyer, make_farmer, make_product


def _make_order(db, buyer, farmer, address, *, status: OrderStatus, total_amount: Decimal) -> Order:
    order = Order(
        buyer_id=buyer.id,
        farmer_id=farmer.id,
        seller_id=farmer.id,
        pickup_address_id=address.id,
        order_number=f"ORD-{uuid.uuid4().hex[:10].upper()}",
        delivery_method=DeliveryMethod.PICKUP,
        status=status,
        subtotal=total_amount,
        total_amount=total_amount,
    )
    db.add(order)
    db.flush()
    return order


def test_dashboard_starts_at_zero_for_a_brand_new_buyer(db):
    buyer = make_buyer(db)
    service = BuyerService(db)

    dashboard = service.get_dashboard(buyer)

    assert dashboard.total_orders == 0
    assert dashboard.pending_orders == 0
    assert dashboard.completed_orders == 0
    assert dashboard.cancelled_orders == 0
    assert dashboard.total_spent == 0
    assert dashboard.favorite_products == 0
    assert dashboard.favorite_farmers == 0
    assert dashboard.saved_addresses == 0


def test_dashboard_counts_orders_by_status(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    address = make_address(db)
    _make_order(
        db, buyer, farmer, address, status=OrderStatus.PENDING, total_amount=Decimal("10000")
    )
    _make_order(
        db, buyer, farmer, address, status=OrderStatus.IN_TRANSIT, total_amount=Decimal("20000")
    )
    _make_order(
        db, buyer, farmer, address, status=OrderStatus.COMPLETED, total_amount=Decimal("30000")
    )
    _make_order(
        db, buyer, farmer, address, status=OrderStatus.CANCELLED, total_amount=Decimal("5000")
    )
    service = BuyerService(db)

    dashboard = service.get_dashboard(buyer)

    assert dashboard.total_orders == 4
    assert dashboard.pending_orders == 2
    assert dashboard.completed_orders == 1
    assert dashboard.cancelled_orders == 1
    assert dashboard.total_spent == 30000.0


def test_dashboard_counts_favorites_and_addresses(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    product = make_product(db, farmer)
    FavoriteService(db).add_farmer_favorite(buyer, farmer.id)
    FavoriteService(db).add_product_favorite(buyer, product.id)
    AddressService(db).create(buyer.user, AddressCreate(address_line="A", latitude=1, longitude=1))
    service = BuyerService(db)

    dashboard = service.get_dashboard(buyer)

    assert dashboard.favorite_farmers == 1
    assert dashboard.favorite_products == 1
    assert dashboard.saved_addresses == 1


def test_dashboard_does_not_leak_other_buyers_data(db):
    buyer_a = make_buyer(db)
    buyer_b = make_buyer(db)
    farmer = make_farmer(db)
    address = make_address(db)
    _make_order(
        db, buyer_a, farmer, address, status=OrderStatus.COMPLETED, total_amount=Decimal("1000")
    )
    _make_order(
        db, buyer_b, farmer, address, status=OrderStatus.COMPLETED, total_amount=Decimal("2000")
    )
    _make_order(
        db, buyer_b, farmer, address, status=OrderStatus.COMPLETED, total_amount=Decimal("3000")
    )
    service = BuyerService(db)

    dashboard_a = service.get_dashboard(buyer_a)

    assert dashboard_a.total_orders == 1
    assert dashboard_a.total_spent == 1000.0


def test_profile_completion_percentage_increases_with_each_field(db):
    buyer = make_buyer(db, company_name="X", description=None)
    service = BuyerService(db)

    empty_score = service.get_dashboard(buyer).profile_completion_percentage

    buyer.description = "Now has a description"
    db.flush()
    with_description = service.get_dashboard(buyer).profile_completion_percentage
    assert with_description > empty_score

    AddressService(db).create(buyer.user, AddressCreate(address_line="A", latitude=1, longitude=1))
    with_address = service.get_dashboard(buyer).profile_completion_percentage
    assert with_address == 100


def test_profile_completion_ignores_tax_id(db):
    """Tax ID is optional and explicitly excluded from completion (spec §14)."""
    buyer = make_buyer(db, description="Filled in", tax_id=None)
    AddressService(db).create(buyer.user, AddressCreate(address_line="A", latitude=1, longitude=1))
    service = BuyerService(db)

    assert service.get_dashboard(buyer).profile_completion_percentage == 100
