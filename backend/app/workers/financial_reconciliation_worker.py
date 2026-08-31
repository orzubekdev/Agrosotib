"""`jobs.financial_reconciliation` (spec §52) — diffs the order-derived
`DailyAnalytics` row (Phase 11) against a freshly-computed ledger-derived
figure for the same day, writes both into `financial_daily_metrics`, and
fires a CRITICAL `AnalyticsAlert` if they don't reconcile within
`reconciliation_tolerance_uzs`. The two are expected to be close but not
byte-identical by construction (GMV nets refunds differently at different
points in each pipeline) — the tolerance exists for that legitimate drift,
not to paper over a real bug."""

from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.analytics_alert import AnalyticsAlert
from app.models.daily_analytics import DailyAnalytics
from app.models.enums import AlertSeverity, LedgerTransactionType
from app.models.financial_daily_metric import FinancialDailyMetric
from app.repositories.ledger_repository import FinancialTransactionRepository


def run_financial_reconciliation(
    db: Session, *, for_date: date | None = None
) -> FinancialDailyMetric:
    target = for_date or (date.today() - timedelta(days=1))
    settings = get_settings()
    ledger = FinancialTransactionRepository(db)

    start, end = _day_bounds(target)
    product_commission = ledger.sum_by_type_and_leg(
        LedgerTransactionType.PLATFORM_COMMISSION, "product", date_from=start, date_to=end
    ) + ledger.sum_by_type_and_leg(
        LedgerTransactionType.PLATFORM_COMMISSION,
        "buyer_service_fee",
        date_from=start,
        date_to=end,
    )
    delivery_revenue = ledger.sum_by_type_and_leg(
        LedgerTransactionType.PLATFORM_COMMISSION, "delivery", date_from=start, date_to=end
    )
    commission = product_commission
    refunds = _sum_for_day(ledger, LedgerTransactionType.REFUND, target)
    driver_payouts = _sum_for_day(ledger, LedgerTransactionType.PAYOUT, target)
    farmer_payouts = _sum_for_day(ledger, LedgerTransactionType.FARMER_EARNING, target)
    buyer_payment = _sum_for_day(ledger, LedgerTransactionType.BUYER_PAYMENT, target)

    ledger_gmv = buyer_payment - refunds
    ledger_revenue = commission + delivery_revenue
    net_revenue = ledger_revenue - refunds

    order_row = db.get(DailyAnalytics, target)
    order_gmv = Decimal(str(order_row.gmv)) if order_row else Decimal("0")
    diff = abs(ledger_gmv - order_gmv)
    tolerance = Decimal(settings.reconciliation_tolerance_uzs)
    reconciled = diff <= tolerance

    row = db.get(FinancialDailyMetric, target)
    if row is None:
        row = FinancialDailyMetric(date=target)
        db.add(row)
    row.gmv = float(ledger_gmv)
    row.revenue = float(ledger_revenue)
    row.commission = float(commission)
    row.delivery_revenue = float(delivery_revenue)
    row.refunds = float(refunds)
    row.driver_payouts = float(driver_payouts)
    row.farmer_payouts = float(farmer_payouts)
    row.net_revenue = float(net_revenue)
    row.reconciliation_diff = float(diff)
    row.reconciled = reconciled

    if not reconciled:
        db.add(
            AnalyticsAlert(
                rule_id=_reconciliation_pseudo_rule_id(db),
                metric="financial_reconciliation_diff",
                value=float(diff),
                threshold=float(tolerance),
                severity=AlertSeverity.CRITICAL,
                message=(
                    f"RECONCILIATION_ERROR for {target.isoformat()}: order-derived GMV "
                    f"{order_gmv} vs ledger-derived {ledger_gmv} (diff {diff})"
                ),
            )
        )

    db.commit()
    return row


def _day_bounds(target: date):
    return datetime.combine(target, time.min, tzinfo=UTC), datetime.combine(
        target, time.max, tzinfo=UTC
    )


def _sum_for_day(ledger: FinancialTransactionRepository, type_, target: date) -> Decimal:
    start, end = _day_bounds(target)
    return ledger.sum_by_type(type_, date_from=start, date_to=end)


def _reconciliation_pseudo_rule_id(db: Session):
    """A `RECONCILIATION_ERROR` alert is fired outside the normal rule-
    evaluation loop (spec §61 names it as its own alert type, distinct from
    the threshold-rule catalogue), but `AnalyticsAlert.rule_id` is a
    NOT NULL FK — this resolves (or creates once) a dedicated system rule
    row for reconciliation alerts to attach to, rather than making the
    column nullable just for this one caller."""
    from app.models.analytics_alert import AnalyticsAlertRule
    from app.models.enums import AlertOperator

    stmt = select(AnalyticsAlertRule).where(
        AnalyticsAlertRule.metric == "financial_reconciliation_diff"
    )
    rule = db.scalar(stmt)
    if rule is None:
        rule = AnalyticsAlertRule(
            metric="financial_reconciliation_diff",
            operator=AlertOperator.GT,
            threshold=0,
            severity=AlertSeverity.CRITICAL,
            enabled=False,  # system-managed, not evaluated by the generic worker
        )
        db.add(rule)
        db.flush()
    return rule.id
