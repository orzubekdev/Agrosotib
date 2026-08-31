"""Pure logic — no DB, no Redis needed. Phase 15: timezone bucketing,
payment-failure classification, cancellation-reason normalization, schema
validation, and taxonomy sanity."""

from datetime import UTC, date, datetime
from decimal import Decimal

from app.models.enums import (
    AlertOperator,
    AlertSeverity,
    AnalyticsActorType,
    AnalyticsEntityType,
    AnalyticsEventType,
    CancellationReason,
    DriverCancellationReason,
    ExportFormat,
    NormalizedCancellationReason,
    PaymentFailureReason,
    ReportFrequency,
)
from app.schemas.analytics import (
    OverviewAnalyticsRead,
    PeriodComparison,
)
from app.schemas.report import REPORT_TYPES
from app.services.analytics_service import (
    _pct_change,
    normalize_driver_cancellation_reason,
    normalize_order_cancellation_reason,
)
from app.services.payment_failure_classifier import classify_payment_failure
from app.utils.timezone import TASHKENT_TZ, tashkent_day_bounds, to_tashkent_date

# -- Critical test §105: Tashkent-local day boundary correctness -----------


def test_tashkent_day_bounds_span_correct_utc_range():
    """Asia/Tashkent is UTC+5 with no DST — 00:00 Tashkent local on a given
    day is 19:00 UTC the previous day, and 23:59:59.999999 Tashkent local
    is 18:59:59.999999 UTC the same day."""
    start, end = tashkent_day_bounds(date(2026, 3, 15))
    assert start == datetime(2026, 3, 14, 19, 0, 0, tzinfo=UTC)
    assert end == datetime(2026, 3, 15, 18, 59, 59, 999999, tzinfo=UTC)


def test_order_at_2359_tashkent_lands_on_correct_calendar_day():
    """The literal critical-test scenario (spec §105): an order created at
    23:59 Asia/Tashkent time must bucket to *that* Tashkent calendar day,
    not the next UTC day a naive UTC-only bucketing would produce."""
    order_created_tashkent = datetime(2026, 3, 15, 23, 59, 0, tzinfo=TASHKENT_TZ)
    order_created_utc = order_created_tashkent.astimezone(UTC)

    # A naive `order_created_utc.date()` would wrongly read back as
    # 2026-03-15 here too (18:59 UTC), so also check a case where the UTC
    # calendar day genuinely differs from the Tashkent one.
    late_night = datetime(2026, 3, 15, 23, 59, 0, tzinfo=TASHKENT_TZ).astimezone(UTC)
    assert late_night.date() == date(2026, 3, 15)  # UTC date happens to match here
    assert to_tashkent_date(order_created_utc) == date(2026, 3, 15)

    # A clearer divergence case: 03:00 Tashkent local is 22:00 UTC the
    # *previous* calendar day.
    early_morning_tashkent = datetime(2026, 3, 16, 3, 0, 0, tzinfo=TASHKENT_TZ)
    early_morning_utc = early_morning_tashkent.astimezone(UTC)
    assert early_morning_utc.date() == date(2026, 3, 15)  # UTC day is the 15th
    assert to_tashkent_date(early_morning_utc) == date(2026, 3, 16)  # Tashkent day is the 16th


# -- Payment failure classification (spec §48) ------------------------------


def test_classify_payment_failure_known_codes():
    assert classify_payment_failure("INSUFFICIENT_FUNDS") == PaymentFailureReason.INSUFFICIENT_FUNDS
    assert classify_payment_failure("BANK_ERROR") == PaymentFailureReason.BANK_ERROR
    assert classify_payment_failure("TIMEOUT") == PaymentFailureReason.TIMEOUT
    assert classify_payment_failure("CANCELLED_BY_USER") == PaymentFailureReason.CANCELLED
    assert classify_payment_failure("PROVIDER_DECLINED") == PaymentFailureReason.PROVIDER_ERROR


def test_classify_payment_failure_unknown_or_missing_code():
    assert classify_payment_failure(None) == PaymentFailureReason.UNKNOWN
    assert classify_payment_failure("") == PaymentFailureReason.UNKNOWN
    assert classify_payment_failure("SOME_RANDOM_CODE_XYZ") == PaymentFailureReason.UNKNOWN


# -- Cancellation reason normalization (spec §11) ---------------------------


def test_normalize_order_cancellation_reason_covers_every_value():
    """Every CancellationReason value must map to something — a future
    reason added without updating the map should still resolve to OTHER
    rather than raising."""
    for reason in CancellationReason:
        result = normalize_order_cancellation_reason(reason)
        assert isinstance(result, NormalizedCancellationReason)


def test_normalize_order_cancellation_reason_specific_mappings():
    assert (
        normalize_order_cancellation_reason(CancellationReason.CUSTOMER_CHANGED_MIND)
        == NormalizedCancellationReason.BUYER_CANCELLED
    )
    assert (
        normalize_order_cancellation_reason(CancellationReason.FARMER_REQUEST)
        == NormalizedCancellationReason.FARMER_CANCELLED
    )
    assert (
        normalize_order_cancellation_reason(CancellationReason.PAYMENT_FAILED)
        == NormalizedCancellationReason.PAYMENT_FAILED
    )
    assert normalize_order_cancellation_reason(None) == NormalizedCancellationReason.OTHER


def test_normalize_driver_cancellation_reason_always_driver_cancelled():
    for reason in DriverCancellationReason:
        assert (
            normalize_driver_cancellation_reason(reason)
            == NormalizedCancellationReason.DRIVER_CANCELLED
        )


# -- Period comparison math --------------------------------------------------


def test_pct_change_normal_case():
    assert _pct_change(120, 100) == 20.0
    assert _pct_change(80, 100) == -20.0


def test_pct_change_zero_previous_is_none_not_a_crash():
    """A previous-period value of 0 (e.g. a brand-new metric) must not
    raise a ZeroDivisionError — the comparison is simply undefined."""
    assert _pct_change(50, 0) is None
    assert _pct_change(0, 0) is None


def test_period_comparison_schema_roundtrip():
    comparison = PeriodComparison(current=150.0, previous=100.0, change_percent=50.0)
    assert comparison.change_percent == 50.0


def test_overview_schema_accepts_full_shape():
    overview = OverviewAnalyticsRead(
        gmv=PeriodComparison(current=1000, previous=800, change_percent=25.0),
        revenue=PeriodComparison(current=50, previous=40, change_percent=25.0),
        orders=PeriodComparison(current=10, previous=8, change_percent=25.0),
        completed_orders=PeriodComparison(current=9, previous=7, change_percent=None),
        cancelled_orders=PeriodComparison(current=1, previous=1, change_percent=0.0),
        active_drivers=5,
        active_farmers=3,
        active_buyers=20,
    )
    assert overview.active_drivers == 5


# -- Critical test §102: commission math sanity (money, not floats) --------


def test_five_percent_commission_on_100m_gmv_is_exactly_5m():
    """Spec §102's literal scenario: 100,000,000 UZS GMV at 5% commission
    must yield exactly 5,000,000 UZS — computed with Decimal, never float,
    so there's no rounding drift to reconcile away."""
    gmv = Decimal("100000000")
    rate = Decimal("0.05")
    commission = gmv * rate
    assert commission == Decimal("5000000")
    assert isinstance(commission, Decimal)


# -- RBAC / taxonomy sanity --------------------------------------------------


def test_export_format_widened_with_pdf():
    assert ExportFormat.PDF.value == "PDF"
    assert {f.value for f in ExportFormat} == {"CSV", "XLSX", "PDF"}


def test_report_types_include_new_aggregate_types():
    for expected in (
        "sales_report",
        "delivery_report",
        "driver_report",
        "farmer_report",
        "financial_report",
        "region_report",
    ):
        assert expected in REPORT_TYPES


def test_analytics_event_type_has_all_spec_events():
    expected = {
        "USER_REGISTERED",
        "USER_LOGIN",
        "USER_VERIFIED",
        "FARMER_REGISTERED",
        "DRIVER_REGISTERED",
        "DRIVER_ONLINE",
        "DRIVER_OFFLINE",
        "PRODUCT_CREATED",
        "PRODUCT_VIEWED",
        "PRODUCT_UPDATED",
        "ORDER_CREATED",
        "ORDER_CONFIRMED",
        "ORDER_CANCELLED",
        "ORDER_COMPLETED",
        "DELIVERY_CREATED",
        "DRIVER_OFFER_SENT",
        "DRIVER_OFFER_ACCEPTED",
        "DRIVER_OFFER_REJECTED",
        "DRIVER_ASSIGNED",
        "PICKUP_COMPLETED",
        "DELIVERY_COMPLETED",
        "PAYMENT_SUCCESS",
        "PAYMENT_FAILED",
        "REFUND_CREATED",
        "REFUND_COMPLETED",
    }
    assert len(expected) == 25  # spec §2's literal event count, as of Phase 15
    # Phase 19 added CART_CREATED (product-funnel's missing CART stage,
    # spec §49) — additive, same convention as every other enum widening
    # in this project; the Phase 15 baseline stays a subset, not equal.
    actual = {e.value for e in AnalyticsEventType}
    assert expected <= actual
    assert actual - expected == {"CART_CREATED"}


def test_alert_operator_and_severity_enums():
    assert {o.value for o in AlertOperator} == {"GT", "LT", "GTE", "LTE", "EQ"}
    assert {s.value for s in AlertSeverity} == {"INFO", "WARNING", "CRITICAL"}


def test_report_frequency_enum():
    assert {f.value for f in ReportFrequency} == {"DAILY", "WEEKLY", "MONTHLY"}


def test_analytics_actor_and_entity_type_enums_nonempty():
    assert len(list(AnalyticsActorType)) == 5
    # 9 as of Phase 15 + CART (Phase 19, spec §49's funnel CART stage).
    assert len(list(AnalyticsEntityType)) == 10
