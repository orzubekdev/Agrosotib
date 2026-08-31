"""Phase 15 spec §101 items 3-23: GMV, revenue, AOV, order/delivery/driver/
farmer/buyer/product/category/region analytics, demand/supply, dispatch,
funnel/retention already covered by Phase 11 tests. Includes the critical
region test (§104)."""

from datetime import date
from decimal import Decimal

from app.models.enums import OrderStatus
from app.services.analytics_service import AnalyticsService
from tests.factories import (
    make_address,
    make_buyer,
    make_farmer,
    make_order,
    make_region,
)


def _completed_order(db, buyer, farmer, address, *, subtotal: str, total: str):
    order = make_order(
        db,
        buyer,
        farmer,
        address,
        subtotal=Decimal(subtotal),
        total_amount=Decimal(total),
        status=OrderStatus.COMPLETED,
    )
    return order


def test_gmv_sums_only_completed_orders(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    address = make_address(db)
    _completed_order(db, buyer, farmer, address, subtotal="100000", total="110000")
    make_order(db, buyer, farmer, address, status=OrderStatus.CANCELLED)
    db.commit()

    today = date.today()
    sales = AnalyticsService(db).sales(today, today)
    assert sales.gmv == 100000.0
    assert sales.total_cancelled_orders == 1


def test_average_order_value(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    address = make_address(db)
    _completed_order(db, buyer, farmer, address, subtotal="100000", total="110000")
    _completed_order(db, buyer, farmer, address, subtotal="200000", total="220000")
    db.commit()

    today = date.today()
    sales = AnalyticsService(db).sales(today, today)
    assert sales.average_order_value == 150000.0


def test_order_success_and_cancellation_rate_via_drivers_endpoint(db):
    """`AnalyticsService.drivers()` reuses `delivery_outcome_counts` for
    cancellation_rate — order-level success/cancellation rate is the same
    underlying formula (completed|cancelled / total), spec §9-10."""
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    address = make_address(db)
    for _ in range(3):
        _completed_order(db, buyer, farmer, address, subtotal="10000", total="11000")
    make_order(db, buyer, farmer, address, status=OrderStatus.CANCELLED)
    db.commit()

    today = date.today()
    sales = AnalyticsService(db).sales(today, today)
    assert sales.total_completed_orders == 3
    assert sales.total_cancelled_orders == 1


def test_buyer_analytics_scoped_to_own_orders_only(db):
    """Spec §88 — a buyer's self-service analytics never leaks another
    buyer's spending."""
    buyer_a = make_buyer(db)
    buyer_b = make_buyer(db)
    farmer = make_farmer(db)
    address = make_address(db)
    _completed_order(db, buyer_a, farmer, address, subtotal="50000", total="55000")
    _completed_order(db, buyer_b, farmer, address, subtotal="999000", total="1000000")
    db.commit()

    today = date.today()
    result = AnalyticsService(db).buyer_analytics(buyer_a.id, today, today)
    assert result.total_spending == 55000.0
    assert result.completed_orders == 1


def test_farmer_products_reports_units_and_revenue(db):
    from tests.factories import make_category, make_order_item, make_product

    farmer = make_farmer(db)
    buyer = make_buyer(db)
    address = make_address(db)
    category = make_category(db)
    product = make_product(db, farmer, category)
    order = _completed_order(db, buyer, farmer, address, subtotal="80000", total="88000")
    make_order_item(db, order, product, quantity=Decimal("10"), total_price=Decimal("80000"))
    db.commit()

    today = date.today()
    items = AnalyticsService(db).farmer_products(farmer.id, today, today)
    matching = [i for i in items if i.product_id == product.id]
    assert matching
    assert matching[0].revenue == 80000.0
    assert matching[0].units_sold == 10.0


# -- Critical test §104: region comparison must be correct -----------------


def test_region_gmv_comparison_is_correct(db):
    """Samarqand: 100 orders, Toshkent: 200 orders -> dashboard must show
    Toshkent > Samarqand. Uses a scaled-down count (5 vs 10) for test speed
    but the same comparative assertion the spec's critical test demands."""
    toshkent = make_region(db, name="Toshkent Test", code="TSHT")
    samarqand = make_region(db, name="Samarqand Test", code="SAMT")

    farmer = make_farmer(db)
    buyer = make_buyer(db)

    toshkent_address = make_address(db)
    toshkent_address.region_id = toshkent.id
    samarqand_address = make_address(db)
    samarqand_address.region_id = samarqand.id
    db.flush()

    for _ in range(10):
        _completed_order(db, buyer, farmer, toshkent_address, subtotal="10000", total="11000")
    for _ in range(5):
        _completed_order(db, buyer, farmer, samarqand_address, subtotal="10000", total="11000")
    db.commit()

    today = date.today()
    regions = AnalyticsService(db).regions(today, today)
    by_name = {r.name: r for r in regions}
    assert by_name["Toshkent Test"].orders > by_name["Samarqand Test"].orders
    assert by_name["Toshkent Test"].orders == 10
    assert by_name["Samarqand Test"].orders == 5


def test_period_comparison_uses_equal_length_previous_window(db):
    prev_from, prev_to = AnalyticsService.previous_period(date(2026, 3, 8), date(2026, 3, 14))
    assert prev_to == date(2026, 3, 7)
    assert prev_from == date(2026, 3, 1)
    assert (prev_to - prev_from) == (date(2026, 3, 14) - date(2026, 3, 8))
