"""Read-only aggregation queries backing `AnalyticsService` (Phase 11 spec
§29-40). Plain PostgreSQL `GROUP BY`/`func.count`/`func.sum` — the MVP-scale
architecture spec §69 explicitly calls for, deferring a real warehouse
(ClickHouse/BigQuery) to a later phase. Every method here is read-only and
side-effect-free; `daily_analytics` pre-aggregation (written by
`jobs.daily_analytics_job`) is a separate, additive optimization layered on
top for history beyond a live query's practical window, not a dependency of
these methods.
"""

import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import case, exists, func, select
from sqlalchemy.orm import Session

from app.models.address import Address
from app.models.analytics_event import AnalyticsEvent
from app.models.buyer import BuyerProfile
from app.models.cart import Cart, CartItem
from app.models.delivery import DeliveryRequest, DriverAssignment, DriverOffer
from app.models.driver import DriverProfile
from app.models.enums import (
    AnalyticsEntityType,
    AnalyticsEventType,
    DeliveryRequestStatus,
    DriverOfferStatus,
    DriverStatus,
    LedgerTransactionType,
    OrderStatus,
    PaymentStatus,
    RefundStatus,
    UserRole,
)
from app.models.farmer import Farm, SellerProfile
from app.models.ledger import FinancialTransaction
from app.models.order import Order, OrderItem
from app.models.payment import Payment, PaymentAttempt
from app.models.product import Product
from app.models.rating import Rating
from app.models.refund import Refund
from app.models.region import Region
from app.models.search_history import SearchHistory
from app.models.user import User

# `f"DRIVER:{id}"` below mirrors `app.services.ledger_service.account_for()`'s
# format exactly — inlined rather than imported to keep this repository from
# reaching into the service layer (api -> service -> repository -> model,
# docs/architecture.md §2).


class AnalyticsRepository:
    def __init__(self, db: Session):
        self.db = db

    # --- Sales / GMV / AOV (spec §29, §37-38) -------------------------

    def daily_order_stats(self, date_from: date, date_to: date) -> dict[date, dict[str, float]]:
        """Per-day {orders, completed, cancelled, gmv} — `gmv` is that day's
        sum of `subtotal` for orders that reached COMPLETED (spec §37:
        "successful order product subtotal", delivery fee excluded)."""
        stmt = (
            select(
                func.date(Order.created_at),
                func.count(),
                func.sum(case((Order.status == OrderStatus.COMPLETED, 1), else_=0)),
                func.sum(case((Order.status == OrderStatus.CANCELLED, 1), else_=0)),
                func.coalesce(
                    func.sum(
                        case((Order.status == OrderStatus.COMPLETED, Order.subtotal), else_=0)
                    ),
                    0,
                ),
            )
            .where(func.date(Order.created_at).between(date_from, date_to))
            .group_by(func.date(Order.created_at))
        )
        result: dict[date, dict[str, float]] = {}
        for day, total, completed, cancelled, gmv in self.db.execute(stmt).all():
            result[day] = {
                "orders": int(total),
                "completed": int(completed or 0),
                "cancelled": int(cancelled or 0),
                "gmv": float(gmv or 0),
            }
        return result

    def refund_total(self, date_from: date, date_to: date) -> Decimal:
        stmt = select(func.coalesce(func.sum(Refund.amount), 0)).where(
            Refund.status == RefundStatus.REFUNDED,
            func.date(Refund.refunded_at).between(date_from, date_to),
        )
        return Decimal(str(self.db.scalar(stmt) or 0))

    def platform_revenue(self, date_from: date, date_to: date) -> Decimal:
        """Sum of every `PLATFORM_COMMISSION` ledger leg posted in the
        window — the ledger-accurate figure (Phase 10's double-entry
        system), not the `transactions`-table legacy path."""
        stmt = select(func.coalesce(func.sum(FinancialTransaction.amount), 0)).where(
            FinancialTransaction.type == LedgerTransactionType.PLATFORM_COMMISSION,
            func.date(FinancialTransaction.created_at).between(date_from, date_to),
        )
        return Decimal(str(self.db.scalar(stmt) or 0))

    # --- Users (spec §30) -----------------------------------------------

    def new_user_counts(self, date_from: date, date_to: date) -> dict[str, int]:
        stmt = (
            select(User.role, func.count())
            .where(func.date(User.created_at).between(date_from, date_to))
            .group_by(User.role)
        )
        counts = {role.value if role else "UNSET": n for role, n in self.db.execute(stmt).all()}
        return counts

    def active_user_count(self, date_from: date, date_to: date) -> int:
        """A buyer who placed at least one order in the window — the
        closest MVP proxy for "active" without a generic activity-log table
        (spec doesn't define one for this phase)."""
        stmt = select(func.count(func.distinct(Order.buyer_id))).where(
            func.date(Order.created_at).between(date_from, date_to)
        )
        return self.db.scalar(stmt) or 0

    def returning_buyer_count(self, date_from: date, date_to: date) -> int:
        """Buyers with an order before the window AND an order inside it."""
        prior_buyers = select(Order.buyer_id).where(func.date(Order.created_at) < date_from)
        stmt = select(func.count(func.distinct(Order.buyer_id))).where(
            func.date(Order.created_at).between(date_from, date_to),
            Order.buyer_id.in_(prior_buyers),
        )
        return self.db.scalar(stmt) or 0

    # --- Drivers (spec §31, §34, §39) ------------------------------------

    def driver_counts_by_status(self) -> dict[str, int]:
        stmt = select(DriverProfile.status, func.count()).group_by(DriverProfile.status)
        return {status.value: n for status, n in self.db.execute(stmt).all()}

    def driver_completed_deliveries(
        self, date_from: date, date_to: date, *, driver_id: uuid.UUID | None = None
    ) -> int:
        stmt = (
            select(func.count())
            .select_from(DriverAssignment)
            .where(
                DriverAssignment.completed_at.is_not(None),
                func.date(DriverAssignment.completed_at).between(date_from, date_to),
            )
        )
        if driver_id is not None:
            stmt = stmt.where(DriverAssignment.driver_id == driver_id)
        return self.db.scalar(stmt) or 0

    def total_active_delivery_seconds(self, date_from: date, date_to: date) -> float:
        """Sum of (completed_at - assigned_at) across assignments completed
        in the window — the numerator for driver utilization (spec §39).
        An approximation: it treats "assigned to a job" as "active", since
        there's no continuous online/offline presence log to derive true
        available-time from (spec §79 excludes building a full BI/tracking
        layer for this MVP)."""
        active_delta = DriverAssignment.completed_at - DriverAssignment.assigned_at
        stmt = select(func.coalesce(func.sum(func.extract("epoch", active_delta)), 0)).where(
            DriverAssignment.completed_at.is_not(None),
            func.date(DriverAssignment.completed_at).between(date_from, date_to),
        )
        return float(self.db.scalar(stmt) or 0)

    def average_driver_earnings(
        self, date_from: date, date_to: date, *, driver_id: uuid.UUID | None = None
    ) -> Decimal:
        stmt = select(func.avg(FinancialTransaction.amount)).where(
            FinancialTransaction.type == LedgerTransactionType.DRIVER_EARNING,
            func.date(FinancialTransaction.created_at).between(date_from, date_to),
        )
        if driver_id is not None:
            stmt = stmt.where(FinancialTransaction.to_account == f"DRIVER:{driver_id}")
        return Decimal(str(self.db.scalar(stmt) or 0))

    def sum_driver_earnings(self, driver_id: uuid.UUID, date_from: date, date_to: date) -> Decimal:
        """Total (not average) driver earning over a range — the per-driver
        performance endpoint wants a sum, not the platform-wide average
        (Phase 13 spec §52, §71)."""
        stmt = select(func.coalesce(func.sum(FinancialTransaction.amount), 0)).where(
            FinancialTransaction.type == LedgerTransactionType.DRIVER_EARNING,
            FinancialTransaction.to_account == f"DRIVER:{driver_id}",
            func.date(FinancialTransaction.created_at).between(date_from, date_to),
        )
        return Decimal(str(self.db.scalar(stmt) or 0))

    def average_assignment_seconds(
        self, date_from: date, date_to: date, *, driver_id: uuid.UUID | None = None
    ) -> float | None:
        """Request created -> a driver accepted (spec §34's "average
        assignment time")."""
        stmt = (
            select(
                func.avg(
                    func.extract("epoch", DriverAssignment.accepted_at - DeliveryRequest.created_at)
                )
            )
            .select_from(DriverAssignment)
            .join(DeliveryRequest, DriverAssignment.delivery_request_id == DeliveryRequest.id)
            .where(
                DriverAssignment.accepted_at.is_not(None),
                func.date(DriverAssignment.accepted_at).between(date_from, date_to),
            )
        )
        if driver_id is not None:
            stmt = stmt.where(DriverAssignment.driver_id == driver_id)
        value = self.db.scalar(stmt)
        return float(value) if value is not None else None

    def average_pickup_seconds(
        self, date_from: date, date_to: date, *, driver_id: uuid.UUID | None = None
    ) -> float | None:
        """Accepted -> picked up."""
        delta = DriverAssignment.picked_up_at - DriverAssignment.accepted_at
        stmt = select(func.avg(func.extract("epoch", delta))).where(
            DriverAssignment.picked_up_at.is_not(None),
            DriverAssignment.accepted_at.is_not(None),
            func.date(DriverAssignment.picked_up_at).between(date_from, date_to),
        )
        if driver_id is not None:
            stmt = stmt.where(DriverAssignment.driver_id == driver_id)
        value = self.db.scalar(stmt)
        return float(value) if value is not None else None

    def average_delivery_seconds(
        self, date_from: date, date_to: date, *, driver_id: uuid.UUID | None = None
    ) -> float | None:
        """Picked up -> delivered (completed)."""
        stmt = select(
            func.avg(
                func.extract("epoch", DriverAssignment.completed_at - DriverAssignment.picked_up_at)
            )
        ).where(
            DriverAssignment.completed_at.is_not(None),
            DriverAssignment.picked_up_at.is_not(None),
            func.date(DriverAssignment.completed_at).between(date_from, date_to),
        )
        if driver_id is not None:
            stmt = stmt.where(DriverAssignment.driver_id == driver_id)
        value = self.db.scalar(stmt)
        return float(value) if value is not None else None

    def average_delivery_distance_km(
        self, date_from: date, date_to: date, *, driver_id: uuid.UUID | None = None
    ) -> float | None:
        stmt = select(func.avg(DeliveryRequest.distance_km)).where(
            DeliveryRequest.status == DeliveryRequestStatus.DELIVERED,
            func.date(DeliveryRequest.created_at).between(date_from, date_to),
        )
        if driver_id is not None:
            stmt = stmt.join(
                DriverAssignment, DriverAssignment.delivery_request_id == DeliveryRequest.id
            ).where(DriverAssignment.driver_id == driver_id)
        value = self.db.scalar(stmt)
        return float(value) if value is not None else None

    def sum_delivery_distance_km(
        self, driver_id: uuid.UUID, date_from: date, date_to: date
    ) -> float:
        """Total distance, not average — spec §52's "Total distance"."""
        stmt = (
            select(func.coalesce(func.sum(DeliveryRequest.distance_km), 0))
            .select_from(DeliveryRequest)
            .join(DriverAssignment, DriverAssignment.delivery_request_id == DeliveryRequest.id)
            .where(
                DriverAssignment.driver_id == driver_id,
                DeliveryRequest.status == DeliveryRequestStatus.DELIVERED,
                func.date(DeliveryRequest.created_at).between(date_from, date_to),
            )
        )
        return float(self.db.scalar(stmt) or 0)

    def delivery_outcome_counts(self, date_from: date, date_to: date) -> dict[str, int]:
        stmt = (
            select(DeliveryRequest.status, func.count())
            .where(func.date(DeliveryRequest.created_at).between(date_from, date_to))
            .group_by(DeliveryRequest.status)
        )
        return {status.value: n for status, n in self.db.execute(stmt).all()}

    # --- Farmers (spec §32) -----------------------------------------------

    def farmer_order_revenue(self, farmer_id: uuid.UUID, date_from: date, date_to: date) -> dict:
        stmt = select(func.count(), func.coalesce(func.sum(Order.subtotal), 0)).where(
            Order.farmer_id == farmer_id,
            Order.status == OrderStatus.COMPLETED,
            func.date(Order.created_at).between(date_from, date_to),
        )
        count, revenue = self.db.execute(stmt).one()
        return {"orders": int(count), "revenue": float(revenue or 0)}

    def top_farmers_by_revenue(
        self, date_from: date, date_to: date, *, limit: int = 10
    ) -> list[tuple]:
        stmt = (
            select(SellerProfile.id, SellerProfile.business_name, func.sum(Order.subtotal))
            .join(Order, Order.farmer_id == SellerProfile.id)
            .where(
                Order.status == OrderStatus.COMPLETED,
                func.date(Order.created_at).between(date_from, date_to),
            )
            .group_by(SellerProfile.id, SellerProfile.business_name)
            .order_by(func.sum(Order.subtotal).desc())
            .limit(limit)
        )
        return list(self.db.execute(stmt).all())

    # --- Products (spec §33) -----------------------------------------------

    def top_products(
        self, date_from: date, date_to: date, *, by: str = "revenue", limit: int = 10
    ) -> list[tuple]:
        order_col = {
            "revenue": func.sum(OrderItem.total_price),
            "quantity": func.sum(OrderItem.quantity),
        }.get(by, func.sum(OrderItem.total_price))
        stmt = (
            select(
                Product.id,
                Product.name,
                func.sum(OrderItem.quantity),
                func.sum(OrderItem.total_price),
            )
            .join(OrderItem, OrderItem.product_id == Product.id)
            .join(Order, OrderItem.order_id == Order.id)
            .where(
                Order.status == OrderStatus.COMPLETED,
                func.date(Order.created_at).between(date_from, date_to),
            )
            .group_by(Product.id, Product.name)
            .order_by(order_col.desc())
            .limit(limit)
        )
        return list(self.db.execute(stmt).all())

    def top_categories(self, date_from: date, date_to: date, *, limit: int = 10) -> list[tuple]:
        stmt = (
            select(Product.category_id, func.sum(OrderItem.total_price))
            .join(OrderItem, OrderItem.product_id == Product.id)
            .join(Order, OrderItem.order_id == Order.id)
            .where(
                Order.status == OrderStatus.COMPLETED,
                func.date(Order.created_at).between(date_from, date_to),
            )
            .group_by(Product.category_id)
            .order_by(func.sum(OrderItem.total_price).desc())
            .limit(limit)
        )
        return list(self.db.execute(stmt).all())

    # --- Funnel (spec §35) -----------------------------------------------

    def funnel_counts(self, date_from: date, date_to: date) -> dict[str, int]:
        registered = (
            self.db.scalar(
                select(func.count())
                .select_from(User)
                .where(func.date(User.created_at).between(date_from, date_to))
            )
            or 0
        )
        became_buyer = (
            self.db.scalar(
                select(func.count())
                .select_from(User)
                .where(
                    func.date(User.created_at).between(date_from, date_to),
                    User.role == UserRole.BUYER,
                )
            )
            or 0
        )
        buyer_ids_in_window = select(User.id).where(
            func.date(User.created_at).between(date_from, date_to), User.role == UserRole.BUYER
        )
        # Orders whose buyer's *user* row falls in this window — funnel is
        # about cohort progression (signed up in window -> did X), not "any
        # order placed in the window" (that's daily_order_stats' job).
        order_created = (
            self.db.scalar(
                select(func.count(func.distinct(Order.buyer_id)))
                .select_from(Order)
                .join(BuyerProfile, Order.buyer_id == BuyerProfile.id)
                .where(BuyerProfile.user_id.in_(buyer_ids_in_window))
            )
            or 0
        )
        payment_successful = (
            self.db.scalar(
                select(func.count(func.distinct(Order.buyer_id)))
                .select_from(Order)
                .join(BuyerProfile, Order.buyer_id == BuyerProfile.id)
                .where(
                    BuyerProfile.user_id.in_(buyer_ids_in_window),
                    Order.status.not_in([OrderStatus.PENDING, OrderStatus.CANCELLED]),
                )
            )
            or 0
        )
        order_completed = (
            self.db.scalar(
                select(func.count(func.distinct(Order.buyer_id)))
                .select_from(Order)
                .join(BuyerProfile, Order.buyer_id == BuyerProfile.id)
                .where(
                    BuyerProfile.user_id.in_(buyer_ids_in_window),
                    Order.status == OrderStatus.COMPLETED,
                )
            )
            or 0
        )
        repeat_order = (
            self.db.scalar(
                select(func.count()).select_from(
                    select(Order.buyer_id)
                    .join(BuyerProfile, Order.buyer_id == BuyerProfile.id)
                    .where(
                        BuyerProfile.user_id.in_(buyer_ids_in_window),
                        Order.status == OrderStatus.COMPLETED,
                    )
                    .group_by(Order.buyer_id)
                    .having(func.count() > 1)
                    .subquery()
                )
            )
            or 0
        )
        return {
            "registered": registered,
            "became_buyer": became_buyer,
            "order_created": order_created,
            "payment_successful": payment_successful,
            "order_completed": order_completed,
            "repeat_order": repeat_order,
        }

    # --- Retention (spec §36) --------------------------------------------

    def retention_cohort(self, cohort_date: date, *, offset_days: int) -> dict[str, int]:
        """Basic cohort calc (spec: "MVPda basic cohort calculation") — of
        the buyers who signed up on `cohort_date`, how many placed an order
        on exactly `cohort_date + offset_days`? Returns {cohort_size,
        retained}. Called once per D1/D7/D30 by the service."""
        cohort_user_ids = select(User.id).where(
            func.date(User.created_at) == cohort_date, User.role == UserRole.BUYER
        )
        cohort_size = (
            self.db.scalar(
                select(func.count()).select_from(User).where(User.id.in_(cohort_user_ids))
            )
            or 0
        )
        target_date = cohort_date + timedelta(days=offset_days)
        retained = (
            self.db.scalar(
                select(func.count(func.distinct(Order.buyer_id)))
                .select_from(Order)
                .join(BuyerProfile, Order.buyer_id == BuyerProfile.id)
                .where(
                    BuyerProfile.user_id.in_(cohort_user_ids),
                    func.date(Order.created_at) == target_date,
                )
            )
            or 0
        )
        return {"cohort_size": cohort_size, "retained": retained}

    # --- Ratings (used by farmer analytics' "average rating") -------------

    def average_rating_for_farmer(self, farmer_id: uuid.UUID) -> float | None:
        stmt = select(func.avg(Rating.rating)).where(
            Rating.to_user_id == SellerProfile.user_id, SellerProfile.id == farmer_id
        )
        value = self.db.scalar(stmt)
        return float(value) if value is not None else None

    # -- Phase 15: driver leaderboard (spec §58) ---------------------------

    def driver_leaderboard(self, date_from: date, date_to: date, *, limit: int = 10) -> list[tuple]:
        stmt = (
            select(
                DriverProfile.id,
                User.full_name,
                func.count(DriverAssignment.id),
                func.coalesce(func.sum(FinancialTransaction.amount), 0),
                DriverProfile.rating,
                DriverProfile.acceptance_rate,
            )
            .select_from(DriverAssignment)
            .join(DriverProfile, DriverAssignment.driver_id == DriverProfile.id)
            .join(User, DriverProfile.user_id == User.id)
            .outerjoin(
                FinancialTransaction,
                (FinancialTransaction.type == LedgerTransactionType.DRIVER_EARNING)
                & (FinancialTransaction.to_account == func.concat("DRIVER:", DriverProfile.id)),
            )
            .where(
                DriverAssignment.completed_at.is_not(None),
                func.date(DriverAssignment.completed_at).between(date_from, date_to),
            )
            .group_by(
                DriverProfile.id,
                User.full_name,
                DriverProfile.rating,
                DriverProfile.acceptance_rate,
            )
            .order_by(func.count(DriverAssignment.id).desc())
            .limit(limit)
        )
        return list(self.db.execute(stmt).all())

    # -- Phase 15: region breakdown (spec §25-26) — grouped off the order's
    # pickup address (the farm's location — always set, unlike
    # delivery_address_id, which is null for PICKUP-method orders). -------

    def region_breakdown(self, date_from: date, date_to: date) -> list[tuple]:
        stmt = (
            select(
                Region.id,
                Region.name,
                func.count(func.distinct(Order.id)),
                func.coalesce(
                    func.sum(
                        case((Order.status == OrderStatus.COMPLETED, Order.subtotal), else_=0)
                    ),
                    0,
                ),
                func.coalesce(
                    func.sum(
                        case((Order.status == OrderStatus.COMPLETED, Order.platform_fee), else_=0)
                    ),
                    0,
                ),
                func.count(func.distinct(DeliveryRequest.id)),
            )
            .select_from(Order)
            .join(Address, Order.pickup_address_id == Address.id)
            .join(Region, Address.region_id == Region.id)
            .outerjoin(DeliveryRequest, DeliveryRequest.order_id == Order.id)
            .where(func.date(Order.created_at).between(date_from, date_to))
            .group_by(Region.id, Region.name)
            .order_by(func.count(func.distinct(Order.id)).desc())
        )
        rows = list(self.db.execute(stmt).all())

        farmers_stmt = (
            select(Region.id, func.count(func.distinct(SellerProfile.id)))
            .select_from(Farm)
            .join(Address, Farm.address_id == Address.id)
            .join(Region, Address.region_id == Region.id)
            .join(SellerProfile, Farm.farmer_id == SellerProfile.id)
            .where(Farm.is_active == True)  # noqa: E712
            .group_by(Region.id)
        )
        farmers_by_region = dict(self.db.execute(farmers_stmt).all())

        drivers_stmt = (
            select(Region.id, func.count(func.distinct(DriverAssignment.driver_id)))
            .select_from(DriverAssignment)
            .join(DeliveryRequest, DriverAssignment.delivery_request_id == DeliveryRequest.id)
            .join(Order, DeliveryRequest.order_id == Order.id)
            .join(Address, Order.pickup_address_id == Address.id)
            .join(Region, Address.region_id == Region.id)
            .where(
                DriverAssignment.completed_at.is_not(None),
                func.date(DriverAssignment.completed_at).between(date_from, date_to),
            )
            .group_by(Region.id)
        )
        drivers_by_region = dict(self.db.execute(drivers_stmt).all())

        return [
            (*row, farmers_by_region.get(row[0], 0), drivers_by_region.get(row[0], 0))
            for row in rows
        ]

    def driver_supply_by_region(self, *, radius_km: float = 50.0) -> list[tuple]:
        """Live "available drivers near this region" (spec §28-30) — a
        driver has no fixed home address in this schema (only a live
        `current_location`), so this counts AVAILABLE drivers within
        `radius_km` of any address already resolved to that region, rather
        than a true polygon-boundary lookup (no region boundary data
        exists — see `region.py` module docstring)."""
        results: list[tuple] = []
        regions = list(self.db.scalars(select(Region).where(Region.code != "UNK")))
        for region in regions:
            near_region = (
                select(Address.id)
                .where(
                    Address.region_id == region.id,
                    func.ST_DWithin(
                        DriverProfile.current_location, Address.location, radius_km * 1000
                    ),
                )
                .correlate(DriverProfile)
            )
            stmt = select(func.count(func.distinct(DriverProfile.id))).where(
                DriverProfile.status == DriverStatus.AVAILABLE,
                DriverProfile.current_location.is_not(None),
                exists(near_region),
            )
            count = self.db.scalar(stmt) or 0
            results.append((region.id, region.name, count))
        return results

    def driver_supply_points(self) -> list[tuple]:
        """Raw AVAILABLE driver locations (spec §28) — admin/dispatch map
        only, never exposed to any non-admin caller."""
        stmt = select(
            DriverProfile.id,
            func.ST_Y(DriverProfile.current_location),
            func.ST_X(DriverProfile.current_location),
        ).where(
            DriverProfile.status == DriverStatus.AVAILABLE,
            DriverProfile.current_location.is_not(None),
        )
        return list(self.db.execute(stmt).all())

    def delivery_heatmap(
        self, date_from: date, date_to: date, *, grid_size_km: float = 5.0
    ) -> list[tuple]:
        """Delivery density grid (spec §27) — buckets each delivery's
        destination into a `grid_size_km` lat/lng cell. A crude equirectangular
        approximation (1 degree latitude ~= 111km) rather than a true
        equal-area projection — adequate at this platform's current
        single-country scale."""
        deg = grid_size_km / 111.0
        lat = func.ST_Y(DeliveryRequest.destination_location)
        lng = func.ST_X(DeliveryRequest.destination_location)
        lat_bucket = func.round(lat / deg) * deg
        lng_bucket = func.round(lng / deg) * deg
        stmt = (
            select(lat_bucket, lng_bucket, func.count())
            .where(func.date(DeliveryRequest.created_at).between(date_from, date_to))
            .group_by(lat_bucket, lng_bucket)
        )
        return list(self.db.execute(stmt).all())

    # -- Phase 15: category trend (spec §41) -------------------------------

    def category_revenue(self, date_from: date, date_to: date) -> dict[uuid.UUID, float]:
        stmt = (
            select(Product.category_id, func.coalesce(func.sum(OrderItem.total_price), 0))
            .join(OrderItem, OrderItem.product_id == Product.id)
            .join(Order, OrderItem.order_id == Order.id)
            .where(
                Order.status == OrderStatus.COMPLETED,
                func.date(Order.created_at).between(date_from, date_to),
                Product.category_id.is_not(None),
            )
            .group_by(Product.category_id)
        )
        return {cid: float(rev or 0) for cid, rev in self.db.execute(stmt).all()}

    # -- Phase 15: product views/conversion (spec §18-20) -------------------

    def product_view_counts(
        self, date_from: date, date_to: date, product_ids: list[uuid.UUID] | None = None
    ) -> dict[uuid.UUID, int]:
        """Views in the window, from `analytics_events` (PRODUCT_VIEWED) —
        distinct from `Product.view_count`, which is an all-time running
        counter with no date dimension."""
        stmt = (
            select(AnalyticsEvent.entity_id, func.count())
            .where(
                AnalyticsEvent.event_type == AnalyticsEventType.PRODUCT_VIEWED,
                AnalyticsEvent.entity_type == AnalyticsEntityType.PRODUCT,
                func.date(AnalyticsEvent.timestamp).between(date_from, date_to),
            )
            .group_by(AnalyticsEvent.entity_id)
        )
        if product_ids:
            stmt = stmt.where(AnalyticsEvent.entity_id.in_(product_ids))
        return {pid: n for pid, n in self.db.execute(stmt).all()}

    def product_order_counts(self, date_from: date, date_to: date) -> dict[uuid.UUID, int]:
        stmt = (
            select(OrderItem.product_id, func.count(func.distinct(OrderItem.order_id)))
            .join(Order, OrderItem.order_id == Order.id)
            .where(func.date(Order.created_at).between(date_from, date_to))
            .group_by(OrderItem.product_id)
        )
        return dict(self.db.execute(stmt).all())

    # -- Phase 15: dispatch analytics (spec §31-32) -------------------------

    def dispatch_stats(self, date_from: date, date_to: date) -> dict:
        per_request_counts = (
            select(func.count(DriverOffer.id).label("n"))
            .select_from(DriverOffer)
            .join(DeliveryRequest, DriverOffer.delivery_request_id == DeliveryRequest.id)
            .where(func.date(DeliveryRequest.created_at).between(date_from, date_to))
            .group_by(DriverOffer.delivery_request_id)
            .subquery()
        )
        avg_offer_count = self.db.scalar(select(func.avg(per_request_counts.c.n)))
        avg_acceptance_seconds = self.db.scalar(
            select(
                func.avg(func.extract("epoch", DriverOffer.responded_at - DriverOffer.sent_at))
            ).where(
                DriverOffer.status == DriverOfferStatus.ACCEPTED,
                func.date(DriverOffer.sent_at).between(date_from, date_to),
            )
        )
        outcomes = self.delivery_outcome_counts(date_from, date_to)
        failed = outcomes.get(DeliveryRequestStatus.FAILED.value, 0)
        total = sum(outcomes.values())
        return {
            "average_offer_count": float(avg_offer_count) if avg_offer_count is not None else None,
            "average_acceptance_seconds": (
                float(avg_acceptance_seconds) if avg_acceptance_seconds is not None else None
            ),
            "no_driver_rate": _rate(failed, total) if total else None,
        }

    # -- Phase 15: price/distance/time distributions (spec §34-36) ----------

    def price_distribution(self, date_from: date, date_to: date) -> dict[str, float | None]:
        stmt = select(
            func.min(DeliveryRequest.total_price),
            func.avg(DeliveryRequest.total_price),
            func.percentile_cont(0.5).within_group(DeliveryRequest.total_price.asc()),
            func.max(DeliveryRequest.total_price),
        ).where(
            DeliveryRequest.total_price.is_not(None),
            func.date(DeliveryRequest.created_at).between(date_from, date_to),
        )
        row = self.db.execute(stmt).one_or_none()
        if row is None:
            return {"minimum": None, "average": None, "median": None, "maximum": None}
        lo, avg, median, hi = row
        return {
            "minimum": float(lo) if lo is not None else None,
            "average": float(avg) if avg is not None else None,
            "median": float(median) if median is not None else None,
            "maximum": float(hi) if hi is not None else None,
        }

    def distance_buckets(self, date_from: date, date_to: date) -> dict[str, int]:
        buckets = {"0-5 km": 0, "5-10 km": 0, "10-20 km": 0, "20-30 km": 0, "30+ km": 0}
        stmt = select(DeliveryRequest.distance_km).where(
            DeliveryRequest.distance_km.is_not(None),
            func.date(DeliveryRequest.created_at).between(date_from, date_to),
        )
        for (km,) in self.db.execute(stmt).all():
            km = float(km)
            if km < 5:
                buckets["0-5 km"] += 1
            elif km < 10:
                buckets["5-10 km"] += 1
            elif km < 20:
                buckets["10-20 km"] += 1
            elif km < 30:
                buckets["20-30 km"] += 1
            else:
                buckets["30+ km"] += 1
        return buckets

    def delivery_time_buckets(self, date_from: date, date_to: date) -> dict[str, int]:
        buckets = {
            "<30 min": 0,
            "30-60 min": 0,
            "1-2 hours": 0,
            "2-4 hours": 0,
            "4+ hours": 0,
        }
        delta = DriverAssignment.completed_at - DriverAssignment.assigned_at
        stmt = select(func.extract("epoch", delta)).where(
            DriverAssignment.completed_at.is_not(None),
            func.date(DriverAssignment.completed_at).between(date_from, date_to),
        )
        for (seconds,) in self.db.execute(stmt).all():
            minutes = float(seconds) / 60
            if minutes < 30:
                buckets["<30 min"] += 1
            elif minutes < 60:
                buckets["30-60 min"] += 1
            elif minutes < 120:
                buckets["1-2 hours"] += 1
            elif minutes < 240:
                buckets["2-4 hours"] += 1
            else:
                buckets["4+ hours"] += 1
        return buckets

    # -- Phase 15: peak hours / peak days (spec §37-38) — Tashkent-local ----

    def peak_hours(self, date_from: date, date_to: date) -> list[tuple]:
        from app.utils.timezone import TASHKENT_TZ

        hour = func.extract("hour", func.timezone(str(TASHKENT_TZ), Order.created_at))
        stmt = (
            select(hour, func.count())
            .where(func.date(Order.created_at).between(date_from, date_to))
            .group_by(hour)
            .order_by(hour)
        )
        return list(self.db.execute(stmt).all())

    def peak_days(self, date_from: date, date_to: date) -> list[tuple]:
        from app.utils.timezone import TASHKENT_TZ

        dow = func.extract("isodow", func.timezone(str(TASHKENT_TZ), Order.created_at))
        stmt = (
            select(dow, func.count())
            .where(func.date(Order.created_at).between(date_from, date_to))
            .group_by(dow)
            .order_by(dow)
        )
        return list(self.db.execute(stmt).all())

    # -- Phase 15: monthly cohort (spec §24) ---------------------------------

    def monthly_cohort(self, cohort_month: date, *, months: int = 4) -> dict:
        """`cohort_month` should be the first day of the month. Returns
        {cohort_size, retention: [month0_count, month1_count, ...]} — a
        buyer counts as "retained" in month N if they placed >=1 completed
        order anywhere in that calendar month."""
        month_start = cohort_month.replace(day=1)
        next_month = (month_start.replace(day=28) + timedelta(days=4)).replace(day=1)
        cohort_user_ids = select(User.id).where(
            User.created_at >= month_start,
            User.created_at < next_month,
            User.role == UserRole.BUYER,
        )
        cohort_size = (
            self.db.scalar(
                select(func.count()).select_from(User).where(User.id.in_(cohort_user_ids))
            )
            or 0
        )
        retention = []
        for i in range(months):
            m_start = _add_months(month_start, i)
            m_end = _add_months(month_start, i + 1)
            retained = (
                self.db.scalar(
                    select(func.count(func.distinct(Order.buyer_id)))
                    .select_from(Order)
                    .join(BuyerProfile, Order.buyer_id == BuyerProfile.id)
                    .where(
                        BuyerProfile.user_id.in_(cohort_user_ids),
                        Order.created_at >= m_start,
                        Order.created_at < m_end,
                    )
                )
                or 0
            )
            retention.append(retained)
        return {"cohort_size": cohort_size, "retention": retention}

    # -- Phase 15: buyer self-service analytics (spec §21) -------------------

    def buyer_stats(self, buyer_id: uuid.UUID, date_from: date, date_to: date) -> dict:
        stmt = select(
            func.count(),
            func.sum(case((Order.status == OrderStatus.COMPLETED, 1), else_=0)),
            func.sum(case((Order.status == OrderStatus.CANCELLED, 1), else_=0)),
            func.coalesce(
                func.sum(
                    case((Order.status == OrderStatus.COMPLETED, Order.total_amount), else_=0)
                ),
                0,
            ),
        ).where(Order.buyer_id == buyer_id, func.date(Order.created_at).between(date_from, date_to))
        total, completed, cancelled, spending = self.db.execute(stmt).one()
        return {
            "orders": int(total or 0),
            "completed_orders": int(completed or 0),
            "cancelled_orders": int(cancelled or 0),
            "total_spending": float(spending or 0),
        }

    def buyer_favorite_categories(
        self, buyer_id: uuid.UUID, date_from: date, date_to: date, *, limit: int = 5
    ) -> list[tuple]:
        stmt = (
            select(Product.category_id, func.sum(OrderItem.total_price))
            .join(OrderItem, OrderItem.product_id == Product.id)
            .join(Order, OrderItem.order_id == Order.id)
            .where(
                Order.buyer_id == buyer_id,
                Order.status == OrderStatus.COMPLETED,
                func.date(Order.created_at).between(date_from, date_to),
                Product.category_id.is_not(None),
            )
            .group_by(Product.category_id)
            .order_by(func.sum(OrderItem.total_price).desc())
            .limit(limit)
        )
        return list(self.db.execute(stmt).all())

    # -- Phase 15: farmer per-product analytics (spec §18) -------------------

    def farmer_product_stats(
        self, farmer_id: uuid.UUID, date_from: date, date_to: date
    ) -> list[tuple]:
        stmt = (
            select(
                Product.id,
                Product.name,
                func.coalesce(func.sum(OrderItem.quantity), 0),
                func.coalesce(func.sum(OrderItem.total_price), 0),
                func.count(func.distinct(OrderItem.order_id)),
            )
            .select_from(Product)
            .outerjoin(
                OrderItem,
                (OrderItem.product_id == Product.id),
            )
            .outerjoin(
                Order,
                (Order.id == OrderItem.order_id)
                & (Order.status == OrderStatus.COMPLETED)
                & (func.date(Order.created_at).between(date_from, date_to)),
            )
            .where(Product.farmer_id == farmer_id)
            .group_by(Product.id, Product.name)
        )
        return list(self.db.execute(stmt).all())

    # -- Phase 15: payment failure reasons (spec §48) ------------------------

    def payment_failure_error_codes(self, date_from: date, date_to: date) -> dict[str, int]:
        stmt = (
            select(PaymentAttempt.error_code, func.count())
            .where(
                PaymentAttempt.status == PaymentStatus.FAILED,
                func.date(PaymentAttempt.created_at).between(date_from, date_to),
            )
            .group_by(PaymentAttempt.error_code)
        )
        return {code or "UNKNOWN": n for code, n in self.db.execute(stmt).all()}

    # -- Phase 15: cancellation reason breakdown (spec §11) ------------------

    def order_cancellation_reasons(self, date_from: date, date_to: date) -> dict[str, int]:
        stmt = (
            select(Order.cancellation_reason, func.count())
            .where(
                Order.status == OrderStatus.CANCELLED,
                func.date(Order.cancelled_at).between(date_from, date_to),
            )
            .group_by(Order.cancellation_reason)
        )
        return {
            (reason.value if reason else "OTHER"): n for reason, n in self.db.execute(stmt).all()
        }

    def driver_cancellation_reasons(self, date_from: date, date_to: date) -> dict[str, int]:
        stmt = (
            select(DriverAssignment.cancellation_reason, func.count())
            .where(
                DriverAssignment.cancelled_at.is_not(None),
                func.date(DriverAssignment.cancelled_at).between(date_from, date_to),
            )
            .group_by(DriverAssignment.cancellation_reason)
        )
        return {
            (reason.value if reason else "OTHER"): n for reason, n in self.db.execute(stmt).all()
        }

    def no_driver_count(self, date_from: date, date_to: date) -> int:
        stmt = select(func.count()).where(
            DeliveryRequest.status == DeliveryRequestStatus.FAILED,
            func.date(DeliveryRequest.updated_at).between(date_from, date_to),
        )
        return self.db.scalar(stmt) or 0

    # -- Phase 15: alert-rule evaluation inputs (spec §61) -------------------

    # -- Phase 15: per-entity daily rollup inputs (spec §13, §17, §18, §21) -

    def all_driver_daily_stats(self, date_from: date, date_to: date) -> list[tuple]:
        """One row per driver with >=1 assignment touched in the window —
        (driver_id, total_jobs, completed_jobs, cancelled_jobs, earnings,
        distance_km). Feeds `driver_daily_metrics`."""
        assignments_stmt = (
            select(
                DriverAssignment.driver_id,
                func.count(),
                func.sum(case((DriverAssignment.completed_at.is_not(None), 1), else_=0)),
                func.sum(case((DriverAssignment.cancelled_at.is_not(None), 1), else_=0)),
            )
            .where(func.date(DriverAssignment.assigned_at).between(date_from, date_to))
            .group_by(DriverAssignment.driver_id)
        )
        rows = {}
        for driver_id, total, completed, cancelled in self.db.execute(assignments_stmt).all():
            rows[driver_id] = {
                "total_jobs": int(total),
                "completed_jobs": int(completed or 0),
                "cancelled_jobs": int(cancelled or 0),
                "earnings": 0.0,
                "distance_km": 0.0,
            }
        earnings_stmt = (
            select(FinancialTransaction.to_account, func.sum(FinancialTransaction.amount))
            .where(
                FinancialTransaction.type == LedgerTransactionType.DRIVER_EARNING,
                func.date(FinancialTransaction.created_at).between(date_from, date_to),
            )
            .group_by(FinancialTransaction.to_account)
        )
        for account, amount in self.db.execute(earnings_stmt).all():
            if not account or not account.startswith("DRIVER:"):
                continue
            driver_id = uuid.UUID(account.split(":", 1)[1])
            if driver_id in rows:
                rows[driver_id]["earnings"] = float(amount or 0)
        distance_stmt = (
            select(
                DriverAssignment.driver_id,
                func.coalesce(func.sum(DeliveryRequest.distance_km), 0),
            )
            .select_from(DriverAssignment)
            .join(DeliveryRequest, DriverAssignment.delivery_request_id == DeliveryRequest.id)
            .where(
                DriverAssignment.completed_at.is_not(None),
                func.date(DriverAssignment.completed_at).between(date_from, date_to),
            )
            .group_by(DriverAssignment.driver_id)
        )
        for driver_id, dist in self.db.execute(distance_stmt).all():
            if driver_id in rows:
                rows[driver_id]["distance_km"] = float(dist or 0)
        return [(driver_id, v) for driver_id, v in rows.items()]

    def all_farmer_daily_stats(self, date_from: date, date_to: date) -> list[tuple]:
        stmt = (
            select(
                Order.farmer_id,
                func.count(func.distinct(Order.id)),
                func.sum(case((Order.status == OrderStatus.CANCELLED, 1), else_=0)),
                func.coalesce(
                    func.sum(
                        case((Order.status == OrderStatus.COMPLETED, Order.subtotal), else_=0)
                    ),
                    0,
                ),
            )
            .where(func.date(Order.created_at).between(date_from, date_to))
            .group_by(Order.farmer_id)
        )
        units_stmt = (
            select(Order.farmer_id, func.coalesce(func.sum(OrderItem.quantity), 0))
            .join(OrderItem, OrderItem.order_id == Order.id)
            .where(
                Order.status == OrderStatus.COMPLETED,
                func.date(Order.created_at).between(date_from, date_to),
            )
            .group_by(Order.farmer_id)
        )
        units_by_farmer = dict(self.db.execute(units_stmt).all())
        return [
            (
                farmer_id,
                int(orders),
                int(cancelled or 0),
                float(units_by_farmer.get(farmer_id, 0)),
                float(revenue or 0),
            )
            for farmer_id, orders, cancelled, revenue in self.db.execute(stmt).all()
        ]

    def all_buyer_daily_stats(self, date_from: date, date_to: date) -> list[tuple]:
        stmt = (
            select(
                Order.buyer_id,
                func.count(func.distinct(Order.id)),
                func.sum(case((Order.status == OrderStatus.CANCELLED, 1), else_=0)),
                func.coalesce(
                    func.sum(
                        case((Order.status == OrderStatus.COMPLETED, Order.total_amount), else_=0)
                    ),
                    0,
                ),
            )
            .where(func.date(Order.created_at).between(date_from, date_to))
            .group_by(Order.buyer_id)
        )
        return [
            (buyer_id, int(orders), int(cancelled or 0), float(spending or 0))
            for buyer_id, orders, cancelled, spending in self.db.execute(stmt).all()
        ]

    def all_product_daily_stats(self, date_from: date, date_to: date) -> list[tuple]:
        stmt = (
            select(
                Product.id,
                func.coalesce(func.sum(OrderItem.quantity), 0),
                func.coalesce(func.sum(OrderItem.total_price), 0),
                func.count(func.distinct(OrderItem.order_id)),
            )
            .select_from(Product)
            .join(OrderItem, OrderItem.product_id == Product.id)
            .join(
                Order,
                (Order.id == OrderItem.order_id)
                & (Order.status == OrderStatus.COMPLETED)
                & (func.date(Order.created_at).between(date_from, date_to)),
            )
            .group_by(Product.id)
        )
        cancelled_stmt = (
            select(OrderItem.product_id, func.count(func.distinct(OrderItem.order_id)))
            .join(Order, OrderItem.order_id == Order.id)
            .where(
                Order.status == OrderStatus.CANCELLED,
                func.date(Order.cancelled_at).between(date_from, date_to),
            )
            .group_by(OrderItem.product_id)
        )
        cancelled_by_product = dict(self.db.execute(cancelled_stmt).all())
        views = self.product_view_counts(date_from, date_to)
        return [
            (
                pid,
                views.get(pid, 0),
                int(orders),
                float(units or 0),
                float(revenue or 0),
                cancelled_by_product.get(pid, 0),
            )
            for pid, units, revenue, orders in self.db.execute(stmt).all()
        ]

    def payment_attempt_counts(self, date_from: date, date_to: date) -> dict[str, int]:
        stmt = (
            select(PaymentAttempt.status, func.count())
            .where(func.date(PaymentAttempt.created_at).between(date_from, date_to))
            .group_by(PaymentAttempt.status)
        )
        return {status.value: n for status, n in self.db.execute(stmt).all()}

    # -- Phase 19: active users, product funnel, abandoned cart/checkout,
    # zero-result search (spec §39-51, §80-82) --------------------------------

    def distinct_actors_since(self, since: datetime) -> int:
        """DAU/WAU/MAU building block (spec §42) — distinct `user_id`s with
        *any* analytics_events row since `since`. Broad by design: this
        codebase has no dedicated session/login-log table to define
        "active" more narrowly against, and every meaningful action already
        emits an analytics event (see the taxonomy in `AnalyticsEventType`)."""
        return (
            self.db.scalar(
                select(func.count(func.distinct(AnalyticsEvent.user_id))).where(
                    AnalyticsEvent.timestamp >= since, AnalyticsEvent.user_id.is_not(None)
                )
            )
            or 0
        )

    def product_funnel_counts(self, date_from: date, date_to: date) -> dict[str, int]:
        """Spec §49 — VIEW/CART/ORDER/PAYMENT/COMPLETED event counts in one
        query, `event_type`-only (no per-product breakdown; that's
        `product_ranking`'s job) since the funnel itself is platform-wide."""
        stmt = (
            select(AnalyticsEvent.event_type, func.count())
            .where(
                func.date(AnalyticsEvent.timestamp).between(date_from, date_to),
                AnalyticsEvent.event_type.in_(
                    [
                        AnalyticsEventType.PRODUCT_VIEWED,
                        AnalyticsEventType.CART_CREATED,
                        AnalyticsEventType.ORDER_CREATED,
                        AnalyticsEventType.PAYMENT_SUCCESS,
                        AnalyticsEventType.ORDER_COMPLETED,
                    ]
                ),
            )
            .group_by(AnalyticsEvent.event_type)
        )
        counts = {event_type.value: n for event_type, n in self.db.execute(stmt).all()}
        return {
            "viewed": counts.get(AnalyticsEventType.PRODUCT_VIEWED.value, 0),
            "cart_added": counts.get(AnalyticsEventType.CART_CREATED.value, 0),
            "order_created": counts.get(AnalyticsEventType.ORDER_CREATED.value, 0),
            "payment_successful": counts.get(AnalyticsEventType.PAYMENT_SUCCESS.value, 0),
            "order_completed": counts.get(AnalyticsEventType.ORDER_COMPLETED.value, 0),
        }

    def abandoned_carts(self, *, older_than: datetime, limit: int = 100) -> list[dict]:
        """Spec §50 — carts whose newest item hasn't moved in `older_than`
        and that still have at least one item (an emptied cart isn't
        "abandoned," it's just empty)."""
        last_activity = func.max(CartItem.updated_at)
        stmt = (
            select(
                Cart.buyer_id,
                func.count(CartItem.id),
                func.sum(CartItem.quantity * CartItem.price_snapshot),
                last_activity,
            )
            .join(CartItem, CartItem.cart_id == Cart.id)
            .group_by(Cart.id, Cart.buyer_id)
            .having(last_activity < older_than)
            .order_by(last_activity.desc())
            .limit(limit)
        )
        return [
            {
                "buyer_id": buyer_id,
                "item_count": item_count,
                "cart_value": float(cart_value or 0),
                "last_updated_at": last_updated_at,
            }
            for buyer_id, item_count, cart_value, last_updated_at in self.db.execute(stmt).all()
        ]

    def abandoned_checkouts(self, *, older_than: datetime, limit: int = 100) -> list[dict]:
        """Spec §51 — an `Order` exists (checkout completed server-side)
        but its payment never succeeded: either no `Payment` row at all, or
        the latest one is still PENDING/PROCESSING/FAILED."""
        latest_payment_status = (
            select(Payment.status)
            .where(Payment.order_id == Order.id)
            .order_by(Payment.created_at.desc())
            .limit(1)
            .correlate(Order)
            .scalar_subquery()
        )
        stmt = (
            select(
                Order.id, Order.order_number, Order.buyer_id, Order.total_amount, Order.created_at
            )
            .where(
                Order.status == OrderStatus.PENDING,
                Order.created_at < older_than,
                latest_payment_status.is_(None) | (latest_payment_status != PaymentStatus.PAID),
            )
            .order_by(Order.created_at.desc())
            .limit(limit)
        )
        return [
            {
                "order_id": order_id,
                "order_number": order_number,
                "buyer_id": buyer_id,
                "total_amount": float(total_amount),
                "created_at": created_at,
            }
            for order_id, order_number, buyer_id, total_amount, created_at in self.db.execute(
                stmt
            ).all()
        ]

    def zero_result_searches(
        self, date_from: date, date_to: date, *, limit: int = 50
    ) -> list[tuple[str, int]]:
        """Spec §80-82 — queries with `result_count == 0`, grouped and
        ranked by how often they were searched. Rows logged before Phase 19
        (`result_count IS NULL`) are excluded rather than miscounted as
        zero-result."""
        stmt = (
            select(SearchHistory.query, func.count())
            .where(
                func.date(SearchHistory.created_at).between(date_from, date_to),
                SearchHistory.result_count == 0,
            )
            .group_by(SearchHistory.query)
            .order_by(func.count().desc())
            .limit(limit)
        )
        return list(self.db.execute(stmt).all())


def _rate(numerator: int, denominator: int) -> float:
    return round(numerator / denominator * 100, 2) if denominator else 0.0


def _add_months(d: date, n: int) -> date:
    month_index = d.month - 1 + n
    year = d.year + month_index // 12
    month = month_index % 12 + 1
    return d.replace(year=year, month=month, day=1)
