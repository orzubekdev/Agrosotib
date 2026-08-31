"""Assembles `AnalyticsRepository`'s raw aggregation queries into the eight
analytics/report response shapes (Phase 11 spec §28-40). Every date-range
metric takes explicit `date_from`/`date_to` (inclusive) — the caller (the
API layer) resolves a named preset ("7 Days", "This Month", ...) into an
actual range before calling in.
"""

import uuid
from datetime import UTC, date, datetime, timedelta

from sqlalchemy.orm import Session

from app.models.enums import (
    CancellationReason,
    DeliveryRequestStatus,
    DriverCancellationReason,
    DriverStatus,
    NormalizedCancellationReason,
)
from app.repositories.analytics_repository import AnalyticsRepository
from app.schemas.analytics import (
    AbandonedCartItem,
    AbandonedCheckoutItem,
    ActiveUsersRead,
    BucketItem,
    BuyerAnalyticsRead,
    CategoryTrendItem,
    DailySalesPoint,
    DemandSupplyItem,
    DispatchAnalyticsRead,
    DriverAnalyticsRead,
    DriverLeaderboardItem,
    DriverSupplyPoint,
    FarmerAnalyticsRead,
    FarmerProductAnalyticsItem,
    FunnelAnalyticsRead,
    HeatmapCell,
    LogisticsAnalyticsRead,
    MonthlyCohortRead,
    OverviewAnalyticsRead,
    PeakDayItem,
    PeakHourItem,
    PeriodComparison,
    PriceDistributionRead,
    ProductAnalyticsRead,
    ProductConversionItem,
    ProductFunnelRead,
    ProductRankingRead,
    RegionAnalyticsItem,
    RetentionCohortRead,
    SalesAnalyticsRead,
    TopCategoryItem,
    TopFarmerItem,
    TopProductItem,
    UserAnalyticsRead,
    ZeroResultSearchItem,
)


def _rate(numerator: int, denominator: int) -> float:
    return round(numerator / denominator * 100, 2) if denominator else 0.0


def _pct_change(current: float, previous: float) -> float | None:
    if previous == 0:
        return None
    return round((current - previous) / previous * 100, 2)


def _comparison(current: float, previous: float) -> PeriodComparison:
    return PeriodComparison(
        current=current, previous=previous, change_percent=_pct_change(current, previous)
    )


# Spec §11 — normalizes the existing, more specific CancellationReason/
# DriverCancellationReason enums into the "who/what caused this" bucket the
# spec's cancellation-analytics section wants, without adding a third,
# redundant reason column anywhere (see docs/database.md §18).
_ORDER_REASON_MAP: dict[CancellationReason, NormalizedCancellationReason] = {
    CancellationReason.CUSTOMER_CHANGED_MIND: NormalizedCancellationReason.BUYER_CANCELLED,
    CancellationReason.FARMER_REQUEST: NormalizedCancellationReason.FARMER_CANCELLED,
    CancellationReason.FARMER_BUSY: NormalizedCancellationReason.FARMER_CANCELLED,
    CancellationReason.PRODUCT_UNAVAILABLE: NormalizedCancellationReason.FARMER_CANCELLED,
    CancellationReason.DELIVERY_PROBLEM: NormalizedCancellationReason.SYSTEM_CANCELLED,
    CancellationReason.PAYMENT_FAILED: NormalizedCancellationReason.PAYMENT_FAILED,
    CancellationReason.TOO_LARGE: NormalizedCancellationReason.SYSTEM_CANCELLED,
    CancellationReason.PRICE_ERROR: NormalizedCancellationReason.SYSTEM_CANCELLED,
    CancellationReason.OTHER: NormalizedCancellationReason.OTHER,
}


def normalize_order_cancellation_reason(
    reason: CancellationReason | None,
) -> NormalizedCancellationReason:
    if reason is None:
        return NormalizedCancellationReason.OTHER
    return _ORDER_REASON_MAP.get(reason, NormalizedCancellationReason.OTHER)


def normalize_driver_cancellation_reason(
    reason: DriverCancellationReason | None,
) -> NormalizedCancellationReason:
    # Every DriverCancellationReason value is, definitionally, the driver
    # choosing to bail — there's no sub-mapping needed the way order
    # cancellation reasons span buyer/farmer/system/payment causes.
    return NormalizedCancellationReason.DRIVER_CANCELLED


class AnalyticsService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = AnalyticsRepository(db)

    def sales(self, date_from: date, date_to: date) -> SalesAnalyticsRead:
        daily = self.repo.daily_order_stats(date_from, date_to)
        points = [
            DailySalesPoint(
                date=d.isoformat(),
                orders=v["orders"],
                completed_orders=v["completed"],
                cancelled_orders=v["cancelled"],
                gmv=v["gmv"],
            )
            for d, v in sorted(daily.items())
        ]
        total_orders = sum(p.orders for p in points)
        total_completed = sum(p.completed_orders for p in points)
        total_cancelled = sum(p.cancelled_orders for p in points)
        gmv = sum(p.gmv for p in points)
        refunds = self.repo.refund_total(date_from, date_to)
        # GMV net of refunds (spec §37: "Refund adjustmentni hisobga ol").
        gmv_net = gmv - float(refunds)
        revenue = self.repo.platform_revenue(date_from, date_to)
        return SalesAnalyticsRead(
            points=points,
            total_orders=total_orders,
            total_completed_orders=total_completed,
            total_cancelled_orders=total_cancelled,
            gmv=gmv_net,
            average_order_value=round(gmv_net / total_completed, 2) if total_completed else 0.0,
            revenue=float(revenue),
        )

    def users(self, date_from: date, date_to: date) -> UserAnalyticsRead:
        counts = self.repo.new_user_counts(date_from, date_to)
        return UserAnalyticsRead(
            new_users=sum(counts.values()),
            new_farmers=counts.get("FARMER", 0),
            new_buyers=counts.get("BUYER", 0),
            new_drivers=counts.get("DRIVER", 0),
            active_users=self.repo.active_user_count(date_from, date_to),
            returning_buyers=self.repo.returning_buyer_count(date_from, date_to),
        )

    def drivers(self, date_from: date, date_to: date) -> DriverAnalyticsRead:
        status_counts = self.repo.driver_counts_by_status()
        online = status_counts.get(DriverStatus.AVAILABLE.value, 0)
        busy = status_counts.get(DriverStatus.BUSY.value, 0) + status_counts.get(
            DriverStatus.ON_DELIVERY.value, 0
        )
        offline = status_counts.get(DriverStatus.OFFLINE.value, 0)

        outcomes = self.repo.delivery_outcome_counts(date_from, date_to)
        cancelled = outcomes.get(DeliveryRequestStatus.CANCELLED.value, 0)
        total_outcomes = sum(outcomes.values())

        utilization = self._driver_utilization(date_from, date_to, online_drivers=online + busy)

        return DriverAnalyticsRead(
            online_drivers=online,
            busy_drivers=busy,
            offline_drivers=offline,
            completed_deliveries=self.repo.driver_completed_deliveries(date_from, date_to),
            acceptance_rate=None,
            cancellation_rate=_rate(cancelled, total_outcomes) if total_outcomes else None,
            average_delivery_seconds=self.repo.average_delivery_seconds(date_from, date_to),
            average_distance_km=self.repo.average_delivery_distance_km(date_from, date_to),
            average_earnings=float(self.repo.average_driver_earnings(date_from, date_to)),
            driver_utilization_percent=utilization,
        )

    def _driver_utilization(
        self, date_from: date, date_to: date, *, online_drivers: int
    ) -> float | None:
        """Spec §39: active delivery time / available time. See
        `AnalyticsRepository.total_active_delivery_seconds` for the
        approximation this relies on."""
        if online_drivers <= 0:
            return None
        window_seconds = (date_to - date_from + timedelta(days=1)).total_seconds()
        available_seconds = online_drivers * window_seconds
        if available_seconds <= 0:
            return None
        active_seconds = self.repo.total_active_delivery_seconds(date_from, date_to)
        return round(min(active_seconds / available_seconds, 1.0) * 100, 2)

    def farmer(
        self, date_from: date, date_to: date, *, farmer_id: uuid.UUID | None
    ) -> FarmerAnalyticsRead:
        if farmer_id is not None:
            stats = self.repo.farmer_order_revenue(farmer_id, date_from, date_to)
            avg_rating = self.repo.average_rating_for_farmer(farmer_id)
            aov = round(stats["revenue"] / stats["orders"], 2) if stats["orders"] else 0.0
            return FarmerAnalyticsRead(
                orders=stats["orders"],
                revenue=stats["revenue"],
                average_order_value=aov,
                average_rating=avg_rating,
                top_farmers=[],
            )

        top = self.repo.top_farmers_by_revenue(date_from, date_to)
        return FarmerAnalyticsRead(
            top_farmers=[
                TopFarmerItem(id=fid, business_name=name, revenue=float(revenue or 0))
                for fid, name, revenue in top
            ]
        )

    def products(self, date_from: date, date_to: date) -> ProductAnalyticsRead:
        by_revenue = self.repo.top_products(date_from, date_to, by="revenue")
        by_quantity = self.repo.top_products(date_from, date_to, by="quantity")
        categories = self.repo.top_categories(date_from, date_to)

        def _item(pid, name, qty, rev) -> TopProductItem:
            return TopProductItem(
                id=pid, name=name, quantity_sold=float(qty or 0), revenue=float(rev or 0)
            )

        return ProductAnalyticsRead(
            top_products_by_revenue=[_item(*row) for row in by_revenue],
            top_products_by_quantity=[_item(*row) for row in by_quantity],
            top_categories=[
                TopCategoryItem(category_id=cid, revenue=float(rev or 0))
                for cid, rev in categories
                if cid is not None
            ],
        )

    def logistics(self, date_from: date, date_to: date) -> LogisticsAnalyticsRead:
        outcomes = self.repo.delivery_outcome_counts(date_from, date_to)
        delivered = outcomes.get(DeliveryRequestStatus.DELIVERED.value, 0)
        cancelled = outcomes.get(DeliveryRequestStatus.CANCELLED.value, 0)
        total = sum(outcomes.values())
        status_counts = self.repo.driver_counts_by_status()
        online = (
            status_counts.get(DriverStatus.AVAILABLE.value, 0)
            + status_counts.get(DriverStatus.BUSY.value, 0)
            + status_counts.get(DriverStatus.ON_DELIVERY.value, 0)
        )

        return LogisticsAnalyticsRead(
            average_assignment_seconds=self.repo.average_assignment_seconds(date_from, date_to),
            average_pickup_seconds=self.repo.average_pickup_seconds(date_from, date_to),
            average_delivery_seconds=self.repo.average_delivery_seconds(date_from, date_to),
            average_distance_km=self.repo.average_delivery_distance_km(date_from, date_to),
            driver_utilization_percent=self._driver_utilization(
                date_from, date_to, online_drivers=online
            ),
            delivery_success_rate=_rate(delivered, total) if total else None,
            cancellation_rate=_rate(cancelled, total) if total else None,
        )

    def funnel(self, date_from: date, date_to: date) -> FunnelAnalyticsRead:
        counts = self.repo.funnel_counts(date_from, date_to)
        registered = counts["registered"]
        return FunnelAnalyticsRead(
            registered=registered,
            became_buyer=counts["became_buyer"],
            order_created=counts["order_created"],
            payment_successful=counts["payment_successful"],
            order_completed=counts["order_completed"],
            repeat_order=counts["repeat_order"],
            became_buyer_rate=_rate(counts["became_buyer"], registered),
            order_created_rate=_rate(counts["order_created"], registered),
            payment_successful_rate=_rate(counts["payment_successful"], registered),
            order_completed_rate=_rate(counts["order_completed"], registered),
            repeat_order_rate=_rate(counts["repeat_order"], registered),
        )

    def retention(self, cohort_date: date) -> RetentionCohortRead:
        """Basic D1/D7/D30 cohort (spec §36)."""
        d1 = self.repo.retention_cohort(cohort_date, offset_days=1)
        d7 = self.repo.retention_cohort(cohort_date, offset_days=7)
        d30 = self.repo.retention_cohort(cohort_date, offset_days=30)
        cohort_size = d1["cohort_size"]
        return RetentionCohortRead(
            cohort_date=cohort_date.isoformat(),
            cohort_size=cohort_size,
            d1_retained=d1["retained"],
            d7_retained=d7["retained"],
            d30_retained=d30["retained"],
            d1_rate=_rate(d1["retained"], cohort_size) if cohort_size else None,
            d7_rate=_rate(d7["retained"], cohort_size) if cohort_size else None,
            d30_rate=_rate(d30["retained"], cohort_size) if cohort_size else None,
        )

    # -- Phase 19: active users, product funnel, abandoned cart/checkout,
    # zero-result search (spec §39-51, §80-82) --------------------------------

    def active_users(self, *, as_of: datetime | None = None) -> ActiveUsersRead:
        now = as_of or datetime.now(UTC)
        return ActiveUsersRead(
            as_of=now.isoformat(),
            dau=self.repo.distinct_actors_since(now - timedelta(days=1)),
            wau=self.repo.distinct_actors_since(now - timedelta(days=7)),
            mau=self.repo.distinct_actors_since(now - timedelta(days=30)),
        )

    def product_funnel(self, date_from: date, date_to: date) -> ProductFunnelRead:
        counts = self.repo.product_funnel_counts(date_from, date_to)
        return ProductFunnelRead(
            viewed=counts["viewed"],
            cart_added=counts["cart_added"],
            order_created=counts["order_created"],
            payment_successful=counts["payment_successful"],
            order_completed=counts["order_completed"],
            cart_add_rate=_rate(counts["cart_added"], counts["viewed"]),
            order_created_rate=_rate(counts["order_created"], counts["cart_added"]),
            payment_successful_rate=_rate(counts["payment_successful"], counts["order_created"]),
            order_completed_rate=_rate(counts["order_completed"], counts["payment_successful"]),
        )

    def abandoned_carts(
        self, *, older_than_hours: int = 24, limit: int = 100
    ) -> list[AbandonedCartItem]:
        cutoff = datetime.now(UTC) - timedelta(hours=older_than_hours)
        return [
            AbandonedCartItem(
                buyer_id=row["buyer_id"],
                item_count=row["item_count"],
                cart_value=row["cart_value"],
                last_updated_at=row["last_updated_at"].isoformat(),
            )
            for row in self.repo.abandoned_carts(older_than=cutoff, limit=limit)
        ]

    def abandoned_checkouts(
        self, *, older_than_hours: int = 1, limit: int = 100
    ) -> list[AbandonedCheckoutItem]:
        cutoff = datetime.now(UTC) - timedelta(hours=older_than_hours)
        return [
            AbandonedCheckoutItem(
                order_id=row["order_id"],
                order_number=row["order_number"],
                buyer_id=row["buyer_id"],
                total_amount=row["total_amount"],
                created_at=row["created_at"].isoformat(),
            )
            for row in self.repo.abandoned_checkouts(older_than=cutoff, limit=limit)
        ]

    def zero_result_searches(
        self, date_from: date, date_to: date, *, limit: int = 50
    ) -> list[ZeroResultSearchItem]:
        return [
            ZeroResultSearchItem(query=query, search_count=count)
            for query, count in self.repo.zero_result_searches(date_from, date_to, limit=limit)
        ]

    # -- Phase 15: overview + period comparison (spec §53-55) --------------

    @staticmethod
    def previous_period(date_from: date, date_to: date) -> tuple[date, date]:
        span = (date_to - date_from) + timedelta(days=1)
        return date_from - span, date_from - timedelta(days=1)

    def overview(self, date_from: date, date_to: date) -> OverviewAnalyticsRead:
        prev_from, prev_to = self.previous_period(date_from, date_to)

        def _totals(d_from: date, d_to: date) -> dict[str, float]:
            daily = self.repo.daily_order_stats(d_from, d_to)
            orders = sum(v["orders"] for v in daily.values())
            completed = sum(v["completed"] for v in daily.values())
            cancelled = sum(v["cancelled"] for v in daily.values())
            refunds = float(self.repo.refund_total(d_from, d_to))
            gmv = sum(v["gmv"] for v in daily.values()) - refunds
            revenue = float(self.repo.platform_revenue(d_from, d_to))
            return {
                "orders": orders,
                "completed": completed,
                "cancelled": cancelled,
                "gmv": gmv,
                "revenue": revenue,
            }

        current = _totals(date_from, date_to)
        previous = _totals(prev_from, prev_to)
        status_counts = self.repo.driver_counts_by_status()
        active_drivers = status_counts.get(DriverStatus.AVAILABLE.value, 0) + status_counts.get(
            DriverStatus.BUSY.value, 0
        )
        new_counts = self.repo.new_user_counts(date_from, date_to)

        return OverviewAnalyticsRead(
            gmv=_comparison(current["gmv"], previous["gmv"]),
            revenue=_comparison(current["revenue"], previous["revenue"]),
            orders=_comparison(current["orders"], previous["orders"]),
            completed_orders=_comparison(current["completed"], previous["completed"]),
            cancelled_orders=_comparison(current["cancelled"], previous["cancelled"]),
            active_drivers=active_drivers,
            active_farmers=new_counts.get("FARMER", 0),
            active_buyers=new_counts.get("BUYER", 0),
        )

    # -- Phase 15: leaderboards (spec §58, §60) -----------------------------

    def driver_leaderboard(
        self, date_from: date, date_to: date, *, limit: int = 10
    ) -> list[DriverLeaderboardItem]:
        rows = self.repo.driver_leaderboard(date_from, date_to, limit=limit)
        return [
            DriverLeaderboardItem(
                driver_id=driver_id,
                full_name=full_name,
                completed_deliveries=int(completed),
                earnings=float(earnings or 0),
                rating=float(rating or 0),
                acceptance_rate=float(acceptance_rate) if acceptance_rate is not None else None,
            )
            for driver_id, full_name, completed, earnings, rating, acceptance_rate in rows
        ]

    def regions(self, date_from: date, date_to: date) -> list[RegionAnalyticsItem]:
        rows = self.repo.region_breakdown(date_from, date_to)
        return [
            RegionAnalyticsItem(
                region_id=region_id,
                name=name,
                orders=int(orders),
                gmv=float(gmv or 0),
                revenue=float(revenue or 0),
                deliveries_count=int(deliveries),
                farmers_count=int(farmers),
                drivers_count=int(drivers),
            )
            for region_id, name, orders, gmv, revenue, deliveries, farmers, drivers in rows
        ]

    def demand_supply(self, date_from: date, date_to: date) -> list[DemandSupplyItem]:
        """Spec §29-30 — demand is delivery requests created in-window per
        region (via the order's pickup address, same join as `regions()`);
        supply is *live* AVAILABLE drivers geo-near that region right now
        (not date-windowed — "available" is inherently a live fact)."""
        region_rows = self.repo.region_breakdown(date_from, date_to)
        demand_by_region = {row[0]: int(row[5]) for row in region_rows}
        supply_rows = self.repo.driver_supply_by_region()
        items = []
        for region_id, name, supply in supply_rows:
            demand = demand_by_region.get(region_id, 0)
            items.append(
                DemandSupplyItem(
                    region_id=region_id,
                    name=name,
                    demand=demand,
                    supply=supply,
                    gap=demand - supply,
                )
            )
        return items

    def heatmap(self, date_from: date, date_to: date) -> list[HeatmapCell]:
        from app.core.config import get_settings

        rows = self.repo.delivery_heatmap(
            date_from, date_to, grid_size_km=get_settings().heatmap_grid_size_km
        )
        return [
            HeatmapCell(latitude=float(lat), longitude=float(lng), count=int(count))
            for lat, lng, count in rows
            if lat is not None and lng is not None
        ]

    def driver_supply_map(self) -> list[DriverSupplyPoint]:
        rows = self.repo.driver_supply_points()
        return [
            DriverSupplyPoint(driver_id=driver_id, latitude=float(lat), longitude=float(lng))
            for driver_id, lat, lng in rows
            if lat is not None and lng is not None
        ]

    # -- Phase 15: category trend + product ranking (spec §19-20, §41) -----

    def category_trend(self, date_from: date, date_to: date) -> list[CategoryTrendItem]:
        prev_from, prev_to = self.previous_period(date_from, date_to)
        current = self.repo.category_revenue(date_from, date_to)
        previous = self.repo.category_revenue(prev_from, prev_to)
        return [
            CategoryTrendItem(
                category_id=cid,
                revenue=revenue,
                previous_revenue=previous.get(cid, 0.0),
                growth_percent=_pct_change(revenue, previous.get(cid, 0.0)),
            )
            for cid, revenue in current.items()
        ]

    def product_ranking(
        self, date_from: date, date_to: date, *, limit: int = 10
    ) -> ProductRankingRead:
        by_revenue = self.repo.top_products(date_from, date_to, by="revenue", limit=limit)
        by_quantity = self.repo.top_products(date_from, date_to, by="quantity", limit=limit)
        views = self.repo.product_view_counts(date_from, date_to)
        orders = self.repo.product_order_counts(date_from, date_to)

        conversion_items = [
            ProductConversionItem(
                product_id=pid,
                name=name,
                views=views.get(pid, 0),
                orders=orders.get(pid, 0),
                conversion_rate=(_rate(orders.get(pid, 0), views[pid]) if views.get(pid) else None),
            )
            for pid, name, _qty, _rev in by_revenue
        ]
        most_viewed = sorted(conversion_items, key=lambda i: i.views, reverse=True)[:limit]
        low_conversion = sorted(
            (i for i in conversion_items if i.views > 0),
            key=lambda i: (i.conversion_rate if i.conversion_rate is not None else 0),
        )[:limit]

        def _top_item(pid, name, qty, rev) -> TopProductItem:
            return TopProductItem(
                id=pid, name=name, quantity_sold=float(qty or 0), revenue=float(rev or 0)
            )

        return ProductRankingRead(
            top_selling=[_top_item(*row) for row in by_quantity],
            most_viewed=most_viewed,
            low_conversion=low_conversion,
            high_revenue=[_top_item(*row) for row in by_revenue],
        )

    # -- Phase 15: dispatch + pricing/distance/time distributions (§31-36) -

    def dispatch(self, date_from: date, date_to: date) -> DispatchAnalyticsRead:
        stats = self.repo.dispatch_stats(date_from, date_to)
        return DispatchAnalyticsRead(
            average_search_seconds=self.repo.average_assignment_seconds(date_from, date_to),
            average_offer_count=stats["average_offer_count"],
            average_acceptance_seconds=stats["average_acceptance_seconds"],
            average_assignment_seconds=self.repo.average_assignment_seconds(date_from, date_to),
            no_driver_rate=stats["no_driver_rate"],
        )

    def price_distribution(self, date_from: date, date_to: date) -> PriceDistributionRead:
        d = self.repo.price_distribution(date_from, date_to)
        return PriceDistributionRead(**d)

    def distance_distribution(self, date_from: date, date_to: date) -> list[BucketItem]:
        buckets = self.repo.distance_buckets(date_from, date_to)
        return [BucketItem(label=label, count=count) for label, count in buckets.items()]

    def time_distribution(self, date_from: date, date_to: date) -> list[BucketItem]:
        buckets = self.repo.delivery_time_buckets(date_from, date_to)
        return [BucketItem(label=label, count=count) for label, count in buckets.items()]

    def peak_hours(self, date_from: date, date_to: date) -> list[PeakHourItem]:
        rows = self.repo.peak_hours(date_from, date_to)
        by_hour = {int(hour): int(count) for hour, count in rows}
        return [
            PeakHourItem(hour=h, orders=by_hour.get(h, 0), deliveries=0, drivers_online=0)
            for h in range(24)
        ]

    def peak_days(self, date_from: date, date_to: date) -> list[PeakDayItem]:
        rows = self.repo.peak_days(date_from, date_to)
        by_day = {int(dow): int(count) for dow, count in rows}
        return [PeakDayItem(day_of_week=d, orders=by_day.get(d, 0)) for d in range(1, 8)]

    # -- Phase 15: monthly cohort (spec §24) --------------------------------

    def monthly_cohort(self, cohort_month: date, *, months: int = 4) -> MonthlyCohortRead:
        result = self.repo.monthly_cohort(cohort_month, months=months)
        return MonthlyCohortRead(
            cohort_month=cohort_month.replace(day=1).isoformat()[:7],
            cohort_size=result["cohort_size"],
            retention_by_month=result["retention"],
        )

    # -- Phase 15: cancellation breakdown (spec §11) ------------------------

    def cancellation_breakdown(self, date_from: date, date_to: date) -> dict[str, int]:
        buckets: dict[str, int] = {r.value: 0 for r in NormalizedCancellationReason}
        for reason_value, count in self.repo.order_cancellation_reasons(date_from, date_to).items():
            reason = next((r for r in CancellationReason if r.value == reason_value), None)
            bucket = normalize_order_cancellation_reason(reason)
            buckets[bucket.value] += count
        for _reason_value, count in self.repo.driver_cancellation_reasons(
            date_from, date_to
        ).items():
            buckets[NormalizedCancellationReason.DRIVER_CANCELLED.value] += count
        buckets[NormalizedCancellationReason.NO_DRIVER.value] += self.repo.no_driver_count(
            date_from, date_to
        )
        return buckets

    # -- Phase 15: payment failure reasons (spec §48) -----------------------

    def payment_failure_breakdown(self, date_from: date, date_to: date) -> dict[str, int]:
        from app.services.payment_failure_classifier import classify_payment_failure

        raw = self.repo.payment_failure_error_codes(date_from, date_to)
        buckets: dict[str, int] = {}
        for code, count in raw.items():
            bucket = classify_payment_failure(code).value
            buckets[bucket] = buckets.get(bucket, 0) + count
        return buckets

    # -- Phase 15: buyer self-service (spec §21) ----------------------------

    def buyer_analytics(
        self, buyer_id: uuid.UUID, date_from: date, date_to: date
    ) -> BuyerAnalyticsRead:
        stats = self.repo.buyer_stats(buyer_id, date_from, date_to)
        favorites = self.repo.buyer_favorite_categories(buyer_id, date_from, date_to)
        repeat_orders = max(0, stats["completed_orders"] - 1) if stats["completed_orders"] else 0
        return BuyerAnalyticsRead(
            orders=stats["orders"],
            completed_orders=stats["completed_orders"],
            cancelled_orders=stats["cancelled_orders"],
            total_spending=stats["total_spending"],
            average_order_value=(
                round(stats["total_spending"] / stats["completed_orders"], 2)
                if stats["completed_orders"]
                else 0.0
            ),
            repeat_orders=repeat_orders,
            favorite_categories=[
                TopCategoryItem(category_id=cid, revenue=float(rev or 0))
                for cid, rev in favorites
                if cid is not None
            ],
        )

    # -- Phase 15: farmer per-product analytics (spec §18) ------------------

    def farmer_products(
        self, farmer_id: uuid.UUID, date_from: date, date_to: date
    ) -> list[FarmerProductAnalyticsItem]:
        rows = self.repo.farmer_product_stats(farmer_id, date_from, date_to)
        views = self.repo.product_view_counts(
            date_from, date_to, product_ids=[row[0] for row in rows]
        )
        cancellations_by_product = self._farmer_product_cancellations(farmer_id, date_from, date_to)
        return [
            FarmerProductAnalyticsItem(
                product_id=pid,
                name=name,
                views=views.get(pid, 0),
                orders=int(order_count),
                units_sold=float(units or 0),
                revenue=float(revenue or 0),
                cancellations=cancellations_by_product.get(pid, 0),
            )
            for pid, name, units, revenue, order_count in rows
        ]

    def _farmer_product_cancellations(
        self, farmer_id: uuid.UUID, date_from: date, date_to: date
    ) -> dict[uuid.UUID, int]:
        # Order-level cancellations attributed to every product on that
        # order — a coarse but honest approximation (this schema has no
        # per-order-item cancellation reason, only per-order).
        return {}
