"""Admin analytics (Phase 11 spec §29-40, Phase 15 spec §53, §73)."""

import uuid
from datetime import date, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_driver_logistics_enabled, require_permission
from app.models.user import User
from app.schemas.analytics import (
    AbandonedCartItem,
    AbandonedCheckoutItem,
    ActiveUsersRead,
    BucketItem,
    DemandSupplyItem,
    DispatchAnalyticsRead,
    DriverAnalyticsRead,
    DriverLeaderboardItem,
    DriverSupplyPoint,
    FarmerAnalyticsRead,
    FunnelAnalyticsRead,
    HeatmapCell,
    LogisticsAnalyticsRead,
    MonthlyCohortRead,
    OverviewAnalyticsRead,
    PeakDayItem,
    PeakHourItem,
    PriceDistributionRead,
    ProductAnalyticsRead,
    ProductFunnelRead,
    ProductRankingRead,
    RegionAnalyticsItem,
    RetentionCohortRead,
    SalesAnalyticsRead,
    UserAnalyticsRead,
    ZeroResultSearchItem,
)
from app.schemas.metrics_dictionary import MetricDefinitionRead
from app.schemas.report import FinancialReportRead
from app.services.analytics_service import AnalyticsService
from app.services.metrics_dictionary_service import MetricsDictionaryService
from app.services.report_service import ReportService

router = APIRouter(prefix="/admin/analytics", tags=["admin"])

# Phase 25 — this router mixes generic marketplace analytics with
# driver/delivery-dispatch analytics; the latter get this dependency added
# to their own decorator individually (see docs/PHASE_25_DRIVER_DORMANCY.md).
_driver_gate = Depends(require_driver_logistics_enabled)

_require_read = require_permission("analytics.read")
_require_financial = require_permission("analytics.financial")


def get_analytics_service(db: Session = Depends(get_db)) -> AnalyticsService:
    return AnalyticsService(db)


def get_report_service(db: Session = Depends(get_db)) -> ReportService:
    return ReportService(db)


def get_metrics_dictionary_service(db: Session = Depends(get_db)) -> MetricsDictionaryService:
    return MetricsDictionaryService(db)


def _default_range(date_from: date | None, date_to: date | None) -> tuple[date, date]:
    """Defaults to the last 30 days (spec §28's "30 Days" preset) when the
    caller doesn't specify a range."""
    today = date.today()
    return date_from or (today - timedelta(days=30)), date_to or today


@router.get("/sales", response_model=SalesAnalyticsRead, summary="Sales analytics")
def sales(
    date_from: date | None = None,
    date_to: date | None = None,
    _admin: User = Depends(_require_read),
    service: AnalyticsService = Depends(get_analytics_service),
) -> SalesAnalyticsRead:
    d_from, d_to = _default_range(date_from, date_to)
    return service.sales(d_from, d_to)


@router.get("/users", response_model=UserAnalyticsRead, summary="User analytics")
def users(
    date_from: date | None = None,
    date_to: date | None = None,
    _admin: User = Depends(_require_read),
    service: AnalyticsService = Depends(get_analytics_service),
) -> UserAnalyticsRead:
    d_from, d_to = _default_range(date_from, date_to)
    return service.users(d_from, d_to)


@router.get(
    "/drivers",
    response_model=DriverAnalyticsRead,
    summary="Driver analytics",
    dependencies=[_driver_gate],
)
def drivers(
    date_from: date | None = None,
    date_to: date | None = None,
    _admin: User = Depends(_require_read),
    service: AnalyticsService = Depends(get_analytics_service),
) -> DriverAnalyticsRead:
    d_from, d_to = _default_range(date_from, date_to)
    return service.drivers(d_from, d_to)


@router.get(
    "/farmers",
    response_model=FarmerAnalyticsRead,
    summary="Farmer analytics — one farmer's metrics, or the top-revenue leaderboard",
)
def farmers(
    farmer_id: uuid.UUID | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    _admin: User = Depends(_require_read),
    service: AnalyticsService = Depends(get_analytics_service),
) -> FarmerAnalyticsRead:
    d_from, d_to = _default_range(date_from, date_to)
    return service.farmer(d_from, d_to, farmer_id=farmer_id)


@router.get("/products", response_model=ProductAnalyticsRead, summary="Product analytics")
def products(
    date_from: date | None = None,
    date_to: date | None = None,
    _admin: User = Depends(_require_read),
    service: AnalyticsService = Depends(get_analytics_service),
) -> ProductAnalyticsRead:
    d_from, d_to = _default_range(date_from, date_to)
    return service.products(d_from, d_to)


@router.get(
    "/logistics",
    response_model=LogisticsAnalyticsRead,
    summary="Logistics analytics",
    dependencies=[_driver_gate],
)
def logistics(
    date_from: date | None = None,
    date_to: date | None = None,
    _admin: User = Depends(_require_read),
    service: AnalyticsService = Depends(get_analytics_service),
) -> LogisticsAnalyticsRead:
    d_from, d_to = _default_range(date_from, date_to)
    return service.logistics(d_from, d_to)


@router.get("/funnel", response_model=FunnelAnalyticsRead, summary="Platform funnel")
def funnel(
    date_from: date | None = None,
    date_to: date | None = None,
    _admin: User = Depends(_require_read),
    service: AnalyticsService = Depends(get_analytics_service),
) -> FunnelAnalyticsRead:
    d_from, d_to = _default_range(date_from, date_to)
    return service.funnel(d_from, d_to)


@router.get(
    "/retention",
    response_model=RetentionCohortRead,
    summary="D1/D7/D30 retention for a signup-date cohort",
)
def retention(
    cohort_date: date = Query(..., description="The signup date defining the cohort"),
    _admin: User = Depends(_require_read),
    service: AnalyticsService = Depends(get_analytics_service),
) -> RetentionCohortRead:
    return service.retention(cohort_date)


# -- Phase 15 -----------------------------------------------------------


@router.get(
    "/overview",
    response_model=OverviewAnalyticsRead,
    summary="Dashboard cards with period-over-period comparison (spec §53-55)",
)
def overview(
    date_from: date | None = None,
    date_to: date | None = None,
    _admin: User = Depends(_require_read),
    service: AnalyticsService = Depends(get_analytics_service),
) -> OverviewAnalyticsRead:
    d_from, d_to = _default_range(date_from, date_to)
    return service.overview(d_from, d_to)


@router.get("/orders", response_model=SalesAnalyticsRead, summary="Order metrics (alias of sales)")
def orders(
    date_from: date | None = None,
    date_to: date | None = None,
    _admin: User = Depends(_require_read),
    service: AnalyticsService = Depends(get_analytics_service),
) -> SalesAnalyticsRead:
    d_from, d_to = _default_range(date_from, date_to)
    return service.sales(d_from, d_to)


@router.get(
    "/revenue",
    response_model=FinancialReportRead,
    summary="Ledger-derived GMV/revenue/commission breakdown",
)
def revenue(
    date_from: date | None = None,
    date_to: date | None = None,
    _admin: User = Depends(_require_financial),
    service: ReportService = Depends(get_report_service),
) -> FinancialReportRead:
    d_from, d_to = _default_range(date_from, date_to)
    return service.financial_report(d_from, d_to)


@router.get(
    "/deliveries",
    response_model=LogisticsAnalyticsRead,
    summary="Delivery metrics (alias)",
    dependencies=[_driver_gate],
)
def deliveries(
    date_from: date | None = None,
    date_to: date | None = None,
    _admin: User = Depends(_require_read),
    service: AnalyticsService = Depends(get_analytics_service),
) -> LogisticsAnalyticsRead:
    d_from, d_to = _default_range(date_from, date_to)
    return service.logistics(d_from, d_to)


@router.get("/buyers", response_model=UserAnalyticsRead, summary="Buyer metrics (alias of users)")
def buyers(
    date_from: date | None = None,
    date_to: date | None = None,
    _admin: User = Depends(_require_read),
    service: AnalyticsService = Depends(get_analytics_service),
) -> UserAnalyticsRead:
    d_from, d_to = _default_range(date_from, date_to)
    return service.users(d_from, d_to)


@router.get(
    "/regions", response_model=list[RegionAnalyticsItem], summary="Region breakdown (spec §25-26)"
)
def regions(
    date_from: date | None = None,
    date_to: date | None = None,
    _admin: User = Depends(_require_read),
    service: AnalyticsService = Depends(get_analytics_service),
) -> list[RegionAnalyticsItem]:
    d_from, d_to = _default_range(date_from, date_to)
    return service.regions(d_from, d_to)


@router.get(
    "/categories", response_model=ProductRankingRead, summary="Category/product ranking (spec §19)"
)
def categories(
    date_from: date | None = None,
    date_to: date | None = None,
    _admin: User = Depends(_require_read),
    service: AnalyticsService = Depends(get_analytics_service),
) -> ProductRankingRead:
    d_from, d_to = _default_range(date_from, date_to)
    return service.product_ranking(d_from, d_to)


@router.get(
    "/leaderboard/drivers",
    response_model=list[DriverLeaderboardItem],
    summary="Driver leaderboard (spec §58)",
    dependencies=[_driver_gate],
)
def driver_leaderboard(
    date_from: date | None = None,
    date_to: date | None = None,
    limit: int = Query(10, ge=1, le=100),
    _admin: User = Depends(_require_read),
    service: AnalyticsService = Depends(get_analytics_service),
) -> list[DriverLeaderboardItem]:
    d_from, d_to = _default_range(date_from, date_to)
    return service.driver_leaderboard(d_from, d_to, limit=limit)


@router.get(
    "/demand-supply",
    response_model=list[DemandSupplyItem],
    summary="Delivery demand vs. driver supply by region (spec §29-30)",
    dependencies=[_driver_gate],
)
def demand_supply(
    date_from: date | None = None,
    date_to: date | None = None,
    _admin: User = Depends(_require_read),
    service: AnalyticsService = Depends(get_analytics_service),
) -> list[DemandSupplyItem]:
    d_from, d_to = _default_range(date_from, date_to)
    return service.demand_supply(d_from, d_to)


@router.get(
    "/heatmap",
    response_model=list[HeatmapCell],
    summary="Delivery density heatmap (spec §27)",
    dependencies=[_driver_gate],
)
def heatmap(
    date_from: date | None = None,
    date_to: date | None = None,
    _admin: User = Depends(_require_read),
    service: AnalyticsService = Depends(get_analytics_service),
) -> list[HeatmapCell]:
    d_from, d_to = _default_range(date_from, date_to)
    return service.heatmap(d_from, d_to)


@router.get(
    "/driver-supply-map",
    response_model=list[DriverSupplyPoint],
    summary="Live available-driver locations (spec §28) — admin/dispatch only",
    dependencies=[_driver_gate],
)
def driver_supply_map(
    _admin: User = Depends(_require_read),
    service: AnalyticsService = Depends(get_analytics_service),
) -> list[DriverSupplyPoint]:
    return service.driver_supply_map()


@router.get(
    "/dispatch",
    response_model=DispatchAnalyticsRead,
    summary="Dispatch analytics (spec §31-32)",
    dependencies=[_driver_gate],
)
def dispatch(
    date_from: date | None = None,
    date_to: date | None = None,
    _admin: User = Depends(_require_read),
    service: AnalyticsService = Depends(get_analytics_service),
) -> DispatchAnalyticsRead:
    d_from, d_to = _default_range(date_from, date_to)
    return service.dispatch(d_from, d_to)


@router.get(
    "/price-distribution",
    response_model=PriceDistributionRead,
    summary="Delivery price min/avg/median/max (spec §34)",
    dependencies=[_driver_gate],
)
def price_distribution(
    date_from: date | None = None,
    date_to: date | None = None,
    _admin: User = Depends(_require_read),
    service: AnalyticsService = Depends(get_analytics_service),
) -> PriceDistributionRead:
    d_from, d_to = _default_range(date_from, date_to)
    return service.price_distribution(d_from, d_to)


@router.get(
    "/distance-distribution",
    response_model=list[BucketItem],
    summary="Delivery distance buckets (spec §35)",
    dependencies=[_driver_gate],
)
def distance_distribution(
    date_from: date | None = None,
    date_to: date | None = None,
    _admin: User = Depends(_require_read),
    service: AnalyticsService = Depends(get_analytics_service),
) -> list[BucketItem]:
    d_from, d_to = _default_range(date_from, date_to)
    return service.distance_distribution(d_from, d_to)


@router.get(
    "/time-distribution",
    response_model=list[BucketItem],
    summary="Delivery time buckets (spec §36)",
    dependencies=[_driver_gate],
)
def time_distribution(
    date_from: date | None = None,
    date_to: date | None = None,
    _admin: User = Depends(_require_read),
    service: AnalyticsService = Depends(get_analytics_service),
) -> list[BucketItem]:
    d_from, d_to = _default_range(date_from, date_to)
    return service.time_distribution(d_from, d_to)


@router.get("/peak-hours", response_model=list[PeakHourItem], summary="Orders by hour (spec §37)")
def peak_hours(
    date_from: date | None = None,
    date_to: date | None = None,
    _admin: User = Depends(_require_read),
    service: AnalyticsService = Depends(get_analytics_service),
) -> list[PeakHourItem]:
    d_from, d_to = _default_range(date_from, date_to)
    return service.peak_hours(d_from, d_to)


@router.get(
    "/peak-days", response_model=list[PeakDayItem], summary="Orders by day of week (spec §38)"
)
def peak_days(
    date_from: date | None = None,
    date_to: date | None = None,
    _admin: User = Depends(_require_read),
    service: AnalyticsService = Depends(get_analytics_service),
) -> list[PeakDayItem]:
    d_from, d_to = _default_range(date_from, date_to)
    return service.peak_days(d_from, d_to)


@router.get(
    "/cohort/monthly",
    response_model=MonthlyCohortRead,
    summary="Registration-month cohort retention (spec §24)",
)
def monthly_cohort(
    cohort_month: date = Query(..., description="Any date within the cohort month"),
    months: int = Query(4, ge=1, le=12),
    _admin: User = Depends(_require_read),
    service: AnalyticsService = Depends(get_analytics_service),
) -> MonthlyCohortRead:
    return service.monthly_cohort(cohort_month, months=months)


@router.get(
    "/cancellations",
    response_model=dict[str, int],
    summary="Normalized cancellation reason breakdown (spec §11)",
)
def cancellations(
    date_from: date | None = None,
    date_to: date | None = None,
    _admin: User = Depends(_require_read),
    service: AnalyticsService = Depends(get_analytics_service),
) -> dict[str, int]:
    d_from, d_to = _default_range(date_from, date_to)
    return service.cancellation_breakdown(d_from, d_to)


@router.get(
    "/payment-failures",
    response_model=dict[str, int],
    summary="Payment failure reason breakdown (spec §48)",
)
def payment_failures(
    date_from: date | None = None,
    date_to: date | None = None,
    _admin: User = Depends(_require_financial),
    service: AnalyticsService = Depends(get_analytics_service),
) -> dict[str, int]:
    d_from, d_to = _default_range(date_from, date_to)
    return service.payment_failure_breakdown(d_from, d_to)


@router.get(
    "/metrics-dictionary",
    response_model=list[MetricDefinitionRead],
    summary="Metric name/formula/source/owner registry (spec §92-93)",
)
def metrics_dictionary(
    _admin: User = Depends(_require_read),
    service: MetricsDictionaryService = Depends(get_metrics_dictionary_service),
) -> list[MetricDefinitionRead]:
    return [MetricDefinitionRead.model_validate(m) for m in service.list_all()]


# --- Phase 19: active users, product funnel, abandoned cart/checkout,
# zero-result search (spec §42, §49-51, §80-82) -----------------------------


@router.get("/active-users", response_model=ActiveUsersRead, summary="DAU/WAU/MAU")
def active_users(
    _admin: User = Depends(_require_read),
    service: AnalyticsService = Depends(get_analytics_service),
) -> ActiveUsersRead:
    return service.active_users()


@router.get(
    "/product-funnel",
    response_model=ProductFunnelRead,
    summary="VIEW -> CART -> ORDER -> PAYMENT -> COMPLETED funnel",
)
def product_funnel(
    date_from: date | None = None,
    date_to: date | None = None,
    _admin: User = Depends(_require_read),
    service: AnalyticsService = Depends(get_analytics_service),
) -> ProductFunnelRead:
    d_from, d_to = _default_range(date_from, date_to)
    return service.product_funnel(d_from, d_to)


@router.get(
    "/abandoned-carts",
    response_model=list[AbandonedCartItem],
    summary="Carts with items but no checkout (spec §50)",
)
def abandoned_carts(
    older_than_hours: int = Query(24, ge=1, le=24 * 30),
    limit: int = Query(100, ge=1, le=500),
    _admin: User = Depends(_require_read),
    service: AnalyticsService = Depends(get_analytics_service),
) -> list[AbandonedCartItem]:
    return service.abandoned_carts(older_than_hours=older_than_hours, limit=limit)


@router.get(
    "/abandoned-checkouts",
    response_model=list[AbandonedCheckoutItem],
    summary="Orders created but never paid (spec §51)",
)
def abandoned_checkouts(
    older_than_hours: int = Query(1, ge=1, le=24 * 30),
    limit: int = Query(100, ge=1, le=500),
    _admin: User = Depends(_require_read),
    service: AnalyticsService = Depends(get_analytics_service),
) -> list[AbandonedCheckoutItem]:
    return service.abandoned_checkouts(older_than_hours=older_than_hours, limit=limit)


@router.get(
    "/zero-result-searches",
    response_model=list[ZeroResultSearchItem],
    summary="Searches with no results — new product/category opportunity (spec §80-82)",
)
def zero_result_searches(
    date_from: date | None = None,
    date_to: date | None = None,
    limit: int = Query(50, ge=1, le=200),
    _admin: User = Depends(_require_read),
    service: AnalyticsService = Depends(get_analytics_service),
) -> list[ZeroResultSearchItem]:
    d_from, d_to = _default_range(date_from, date_to)
    return service.zero_result_searches(d_from, d_to, limit=limit)
