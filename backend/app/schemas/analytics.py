import uuid

from pydantic import BaseModel


class DateRangeQuery(BaseModel):
    date_from: str
    date_to: str


class DailySalesPoint(BaseModel):
    date: str
    orders: int
    completed_orders: int
    cancelled_orders: int
    gmv: float


class SalesAnalyticsRead(BaseModel):
    """Spec §29, §37-38."""

    points: list[DailySalesPoint]
    total_orders: int
    total_completed_orders: int
    total_cancelled_orders: int
    gmv: float
    average_order_value: float
    revenue: float


class UserAnalyticsRead(BaseModel):
    """Spec §30."""

    new_users: int
    new_farmers: int
    new_buyers: int
    new_drivers: int
    active_users: int
    returning_buyers: int


class DriverAnalyticsRead(BaseModel):
    """Spec §31, §34, §39."""

    online_drivers: int
    busy_drivers: int
    offline_drivers: int
    completed_deliveries: int
    acceptance_rate: float | None
    cancellation_rate: float | None
    average_delivery_seconds: float | None
    average_distance_km: float | None
    average_earnings: float
    driver_utilization_percent: float | None


class TopFarmerItem(BaseModel):
    id: uuid.UUID
    business_name: str
    revenue: float


class FarmerAnalyticsRead(BaseModel):
    """Spec §32 — either a single farmer's own metrics (`farmer_id` given)
    or, for the admin-wide view, the top-revenue leaderboard."""

    orders: int | None = None
    revenue: float | None = None
    average_order_value: float | None = None
    average_rating: float | None = None
    top_farmers: list[TopFarmerItem] = []


class TopProductItem(BaseModel):
    id: uuid.UUID
    name: str
    quantity_sold: float
    revenue: float


class TopCategoryItem(BaseModel):
    category_id: uuid.UUID
    revenue: float


class ProductAnalyticsRead(BaseModel):
    """Spec §33."""

    top_products_by_revenue: list[TopProductItem]
    top_products_by_quantity: list[TopProductItem]
    top_categories: list[TopCategoryItem]


class LogisticsAnalyticsRead(BaseModel):
    """Spec §34."""

    average_assignment_seconds: float | None
    average_pickup_seconds: float | None
    average_delivery_seconds: float | None
    average_distance_km: float | None
    driver_utilization_percent: float | None
    delivery_success_rate: float | None
    cancellation_rate: float | None


class FunnelAnalyticsRead(BaseModel):
    """Spec §35 — conversion rates computed relative to `registered`."""

    registered: int
    became_buyer: int
    order_created: int
    payment_successful: int
    order_completed: int
    repeat_order: int
    became_buyer_rate: float
    order_created_rate: float
    payment_successful_rate: float
    order_completed_rate: float
    repeat_order_rate: float


class RetentionCohortRead(BaseModel):
    """Spec §36 — one row per cohort day."""

    cohort_date: str
    cohort_size: int
    d1_retained: int
    d7_retained: int
    d30_retained: int
    d1_rate: float | None
    d7_rate: float | None
    d30_rate: float | None


# -- Phase 15: Analytics, BI & Business Intelligence -------------------


class PeriodComparison(BaseModel):
    """A metric's current-period value vs the immediately preceding
    period of equal length (spec §55)."""

    current: float
    previous: float
    change_percent: float | None


class OverviewAnalyticsRead(BaseModel):
    """Spec §53 admin dashboard cards, with period-over-period comparison
    (spec §54-55)."""

    gmv: PeriodComparison
    revenue: PeriodComparison
    orders: PeriodComparison
    completed_orders: PeriodComparison
    cancelled_orders: PeriodComparison
    active_drivers: int
    active_farmers: int
    active_buyers: int


class DriverLeaderboardItem(BaseModel):
    driver_id: uuid.UUID
    full_name: str
    completed_deliveries: int
    earnings: float
    rating: float
    acceptance_rate: float | None


class RegionAnalyticsItem(BaseModel):
    region_id: uuid.UUID
    name: str
    orders: int
    gmv: float
    revenue: float
    deliveries_count: int
    drivers_count: int
    farmers_count: int


class CategoryTrendItem(BaseModel):
    category_id: uuid.UUID
    revenue: float
    previous_revenue: float
    growth_percent: float | None


class ProductConversionItem(BaseModel):
    product_id: uuid.UUID
    name: str
    views: int
    orders: int
    conversion_rate: float | None


class ProductRankingRead(BaseModel):
    """Spec §19 rankings — TOP_SELLING/MOST_VIEWED/LOW_CONVERSION/
    HIGH_REVENUE, each a top-N list over the same window."""

    top_selling: list[TopProductItem]
    most_viewed: list[ProductConversionItem]
    low_conversion: list[ProductConversionItem]
    high_revenue: list[TopProductItem]


class DemandSupplyItem(BaseModel):
    region_id: uuid.UUID
    name: str
    demand: int
    supply: int
    gap: int


class DispatchAnalyticsRead(BaseModel):
    """Spec §31."""

    average_search_seconds: float | None
    average_offer_count: float | None
    average_acceptance_seconds: float | None
    average_assignment_seconds: float | None
    no_driver_rate: float | None


class PriceDistributionRead(BaseModel):
    """Spec §34."""

    minimum: float | None
    average: float | None
    median: float | None
    maximum: float | None


class BucketItem(BaseModel):
    label: str
    count: int


class PeakHourItem(BaseModel):
    hour: int
    orders: int
    deliveries: int
    drivers_online: int


class PeakDayItem(BaseModel):
    day_of_week: int  # ISO: 1=Monday .. 7=Sunday
    orders: int


class MonthlyCohortRead(BaseModel):
    """Spec §24 — registration-month cohort, month-index retention."""

    cohort_month: str
    cohort_size: int
    retention_by_month: list[int]  # index 0 = month 0 (signup month itself)


class BuyerAnalyticsRead(BaseModel):
    """Spec §21 — self-service, one buyer's own numbers."""

    orders: int
    completed_orders: int
    cancelled_orders: int
    total_spending: float
    average_order_value: float
    repeat_orders: int
    favorite_categories: list[TopCategoryItem]


class FarmerProductAnalyticsItem(BaseModel):
    """Spec §18 — per-product breakdown for a farmer's own products."""

    product_id: uuid.UUID
    name: str
    views: int
    orders: int
    units_sold: float
    revenue: float
    cancellations: int


class DriverEarningsPeriodRead(BaseModel):
    """Spec §16."""

    today: float
    week: float
    month: float
    year: float
    all_time: float


class HeatmapCell(BaseModel):
    """Spec §27 — one grid cell of `heatmap_grid_size_km` in the delivery
    density heatmap."""

    latitude: float
    longitude: float
    count: int


class DriverSupplyPoint(BaseModel):
    """Spec §28 — one currently-AVAILABLE driver's last known location,
    admin/dispatch only."""

    driver_id: uuid.UUID
    latitude: float
    longitude: float


class CancellationBreakdownItem(BaseModel):
    """Spec §11 — normalized cancellation taxonomy, computed at report
    time from the existing CancellationReason/DriverCancellationReason
    columns (never stored as its own column, see docs/database.md §18)."""

    reason: str
    count: int


class ActiveUsersRead(BaseModel):
    """Phase 19 spec §42 — DAU/WAU/MAU, all measured as of `as_of` (a
    single distinct-actor count over `analytics_events` in the trailing
    1/7/30-day window — see docs/business-logic.md §22 for why this
    definition was chosen over a dedicated session/login-log table)."""

    as_of: str
    dau: int
    wau: int
    mau: int


class ProductFunnelRead(BaseModel):
    """Phase 19 spec §49 — VIEW -> CART_ADD -> ORDER_CREATED (= checkout in
    this codebase's architecture) -> PAYMENT_SUCCESS -> ORDER_COMPLETED,
    each stage's conversion computed relative to the *previous* stage (not
    relative to VIEW like the registration funnel above) — see docs/
    business-logic.md §22 for the CART/CHECKOUT-stage-collapse note."""

    viewed: int
    cart_added: int
    order_created: int
    payment_successful: int
    order_completed: int
    cart_add_rate: float
    order_created_rate: float
    payment_successful_rate: float
    order_completed_rate: float


class AbandonedCartItem(BaseModel):
    """Spec §50 — a cart with items that never reached checkout."""

    buyer_id: uuid.UUID
    item_count: int
    cart_value: float
    last_updated_at: str


class AbandonedCheckoutItem(BaseModel):
    """Spec §51 — an order created (checkout completed) but never paid."""

    order_id: uuid.UUID
    order_number: str
    buyer_id: uuid.UUID
    total_amount: float
    created_at: str


class ZeroResultSearchItem(BaseModel):
    """Spec §80-82 — a query that was searched often and returned nothing,
    i.e. a candidate new-product/category opportunity."""

    query: str
    search_count: int
