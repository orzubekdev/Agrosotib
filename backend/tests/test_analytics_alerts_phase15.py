"""Phase 15 spec §101 items 23, 31: alert rules + evaluation, and financial
reconciliation — including the critical financial test (§102) run against a
real DB/ledger."""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from app.models.enums import AlertOperator, AlertSeverity, LedgerTransactionType, OrderStatus
from app.services.analytics_alert_service import AnalyticsAlertService
from app.workers.financial_reconciliation_worker import run_financial_reconciliation
from tests.factories import (
    make_address,
    make_alert_rule,
    make_buyer,
    make_farmer,
    make_financial_transaction,
    make_order,
)


def test_alert_fires_when_metric_crosses_threshold(db):
    """cancellation_rate > 15% with 2/4 orders cancelled (50%) must fire."""
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    address = make_address(db)
    yesterday = date.today() - timedelta(days=1)

    for _ in range(2):
        order = make_order(db, buyer, farmer, address, status=OrderStatus.COMPLETED)
        order.created_at = datetime.combine(yesterday, datetime.min.time(), tzinfo=UTC)
    for _ in range(2):
        order = make_order(db, buyer, farmer, address, status=OrderStatus.CANCELLED)
        order.created_at = datetime.combine(yesterday, datetime.min.time(), tzinfo=UTC)
    db.flush()

    make_alert_rule(db, metric="cancellation_rate", operator=AlertOperator.GT, threshold=15)
    db.commit()

    fired = AnalyticsAlertService(db).evaluate_all()
    assert len(fired) == 1
    assert fired[0].metric == "cancellation_rate"
    assert fired[0].severity == AlertSeverity.WARNING


def test_alert_does_not_refire_within_cooldown(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    address = make_address(db)
    yesterday = date.today() - timedelta(days=1)
    order = make_order(db, buyer, farmer, address, status=OrderStatus.CANCELLED)
    order.created_at = datetime.combine(yesterday, datetime.min.time(), tzinfo=UTC)
    db.flush()

    make_alert_rule(db, metric="cancellation_rate", operator=AlertOperator.GT, threshold=0)
    db.commit()

    service = AnalyticsAlertService(db)
    first_run = service.evaluate_all()
    second_run = service.evaluate_all()
    assert len(first_run) == 1
    assert len(second_run) == 0  # still within alert_recheck_cooldown_minutes


def test_disabled_rule_is_never_evaluated(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    address = make_address(db)
    yesterday = date.today() - timedelta(days=1)
    order = make_order(db, buyer, farmer, address, status=OrderStatus.CANCELLED)
    order.created_at = datetime.combine(yesterday, datetime.min.time(), tzinfo=UTC)
    db.flush()

    make_alert_rule(
        db, metric="cancellation_rate", operator=AlertOperator.GT, threshold=0, enabled=False
    )
    db.commit()

    fired = AnalyticsAlertService(db).evaluate_all()
    assert fired == []


# -- Critical test §102: financial reconciliation ---------------------------


def test_financial_reconciliation_matches_order_and_ledger_gmv(db):
    """100,000,000 UZS GMV at 5% commission -> ledger and order-derived
    figures must reconcile (diff within tolerance)."""
    from app.models.daily_analytics import DailyAnalytics

    yesterday = date.today() - timedelta(days=1)
    buyer_payment = Decimal("100000000")
    commission = Decimal("5000000")

    make_financial_transaction(
        db,
        type=LedgerTransactionType.BUYER_PAYMENT,
        amount=buyer_payment,
        created_at=datetime.combine(yesterday, datetime.min.time(), tzinfo=UTC),
    )
    make_financial_transaction(
        db,
        type=LedgerTransactionType.PLATFORM_COMMISSION,
        reference_type="product",
        amount=commission,
        created_at=datetime.combine(yesterday, datetime.min.time(), tzinfo=UTC),
    )
    db.add(
        DailyAnalytics(
            date=yesterday,
            gmv=float(buyer_payment),
            revenue=float(commission),
        )
    )
    db.commit()

    row = run_financial_reconciliation(db, for_date=yesterday)
    assert row.reconciled is True
    assert row.gmv == float(buyer_payment)


def test_financial_reconciliation_flags_mismatch(db):
    from app.models.analytics_alert import AnalyticsAlert
    from app.models.daily_analytics import DailyAnalytics

    yesterday = date.today() - timedelta(days=1)
    make_financial_transaction(
        db,
        type=LedgerTransactionType.BUYER_PAYMENT,
        amount=Decimal("100000000"),
        created_at=datetime.combine(yesterday, datetime.min.time(), tzinfo=UTC),
    )
    # Deliberately wrong order-derived figure.
    db.add(DailyAnalytics(date=yesterday, gmv=50000000.0, revenue=0.0))
    db.commit()

    row = run_financial_reconciliation(db, for_date=yesterday)
    assert row.reconciled is False

    from sqlalchemy import select

    stmt = select(AnalyticsAlert).where(AnalyticsAlert.metric == "financial_reconciliation_diff")
    alerts = list(db.scalars(stmt))
    assert len(alerts) == 1
    assert alerts[0].severity == AlertSeverity.CRITICAL
