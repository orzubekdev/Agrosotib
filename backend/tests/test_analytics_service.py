"""Sales/GMV/AOV + retention analytics (Phase 11 spec §29, §36-38, tests
#15-16, #20). DB required."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.models.enums import OrderStatus, UserRole
from app.services.analytics_service import AnalyticsService
from tests.factories import make_address, make_buyer, make_farmer, make_order, make_user


def test_sales_gmv_sums_completed_order_subtotals(db):
    today = datetime.now(UTC).date()
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    address = make_address(db)
    make_order(
        db,
        buyer,
        farmer,
        address,
        subtotal=Decimal("100000"),
        status=OrderStatus.COMPLETED,
    )
    make_order(
        db,
        buyer,
        farmer,
        address,
        subtotal=Decimal("999999"),
        status=OrderStatus.PENDING,  # not completed — must not count toward GMV
    )
    db.commit()

    result = AnalyticsService(db).sales(today, today)
    assert result.gmv == 100000.0
    assert result.total_completed_orders == 1


def test_average_order_value_is_gmv_over_completed_orders(db):
    today = datetime.now(UTC).date()
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    address = make_address(db)
    make_order(db, buyer, farmer, address, subtotal=Decimal("100000"), status=OrderStatus.COMPLETED)
    make_order(db, buyer, farmer, address, subtotal=Decimal("200000"), status=OrderStatus.COMPLETED)
    db.commit()

    result = AnalyticsService(db).sales(today, today)
    assert result.average_order_value == 150000.0


def test_average_order_value_is_zero_with_no_completed_orders(db):
    today = datetime.now(UTC).date()
    result = AnalyticsService(db).sales(today, today)
    assert result.average_order_value == 0.0


def test_user_analytics_counts_new_signups_by_role(db):
    today = datetime.now(UTC).date()
    make_user(db, UserRole.FARMER)
    make_user(db, UserRole.BUYER)
    make_user(db, UserRole.BUYER)
    db.commit()

    result = AnalyticsService(db).users(today, today)
    assert result.new_farmers == 1
    assert result.new_buyers == 2


def test_retention_cohort_counts_buyers_who_returned_on_exactly_d1(db):
    """A buyer whose User row was created "yesterday" (cohort_date) and who
    placed an order today (cohort_date + 1) counts as D1-retained."""
    yesterday = datetime.now(UTC).date() - timedelta(days=1)
    buyer = make_buyer(db)
    buyer.user.created_at = datetime.combine(yesterday, datetime.min.time(), tzinfo=UTC)
    farmer = make_farmer(db)
    address = make_address(db)
    order = make_order(db, buyer, farmer, address)
    order.created_at = datetime.now(UTC)
    db.commit()

    result = AnalyticsService(db).retention(yesterday)
    assert result.cohort_size == 1
    assert result.d1_retained == 1
    assert result.d1_rate == 100.0
