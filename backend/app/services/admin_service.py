"""Generic admin: dashboard aggregation, cross-role user management, and
global search (Phase 11 spec §5-9, §47). Per-role management (farmers/
drivers/buyers) stays in their own Phase 4-8 services — this is deliberately
the layer *above* those, for the surface that has no natural role-specific
home.
"""

import uuid
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import UserNotFoundError
from app.models.enums import UserAccountStatus, UserRole
from app.models.user import User
from app.repositories.admin_repository import AdminDashboardRepository, AdminSearchRepository
from app.repositories.analytics_repository import AnalyticsRepository
from app.repositories.order_repository import OrderRepository
from app.repositories.payment_repository import PaymentRepository
from app.repositories.rating_repository import RatingRepository
from app.repositories.user_repository import UserRepository
from app.schemas.admin import (
    AdminDashboardRead,
    AdminSearchResult,
    AdminUserListFilters,
    SearchDriverItem,
    SearchFarmerItem,
    SearchOrderItem,
    SearchPaymentItem,
    SearchProductItem,
    SearchUserItem,
    UserStatusUpdate,
)


class AdminService:
    def __init__(self, db: Session):
        self.db = db
        self.users = UserRepository(db)
        self.orders = OrderRepository(db)
        self.payments = PaymentRepository(db)
        self.ratings = RatingRepository(db)
        self.dashboard_repo = AdminDashboardRepository(db)
        self.search_repo = AdminSearchRepository(db)
        self.analytics = AnalyticsRepository(db)

    def dashboard(self) -> AdminDashboardRead:
        today = datetime.now(UTC).date()
        daily = self.analytics.daily_order_stats(today, today).get(today, {"orders": 0, "gmv": 0.0})
        revenue = self.analytics.platform_revenue(today, today)
        # Phase 25: the driver/delivery dispatch figures stay at 0 while
        # DRIVER_LOGISTICS_ENABLED=false — nothing can dispatch, so there's
        # nothing live to report (docs/PHASE_25_DRIVER_DORMANCY.md).
        driver_logistics_enabled = get_settings().driver_logistics_enabled

        return AdminDashboardRead(
            total_users=self.dashboard_repo.total_users(),
            total_farmers=self.dashboard_repo.total_by_role(UserRole.SELLER),
            total_buyers=self.dashboard_repo.total_by_role(UserRole.BUYER),
            total_drivers=self.dashboard_repo.total_by_role(UserRole.DRIVER),
            today_orders=daily.get("orders", 0),
            today_deliveries=(
                self.dashboard_repo.today_delivery_count(today) if driver_logistics_enabled else 0
            ),
            today_gmv=daily.get("gmv", 0.0),
            today_revenue=float(revenue),
            active_drivers=(
                self.dashboard_repo.active_drivers() if driver_logistics_enabled else 0
            ),
            active_deliveries=(
                self.dashboard_repo.active_deliveries() if driver_logistics_enabled else 0
            ),
            pending_orders=self.dashboard_repo.pending_orders(),
            pending_payments=self.dashboard_repo.pending_payments(),
            pending_refunds=self.dashboard_repo.pending_refunds(),
            pending_payouts=self.dashboard_repo.pending_payouts(),
        )

    def list_users(
        self, filters: AdminUserListFilters, *, page: int, page_size: int
    ) -> tuple[list[User], int]:
        return self.users.list_admin_paginated(
            role=filters.role,
            status=filters.status,
            search=filters.search,
            created_after=filters.created_after,
            created_before=filters.created_before,
            page=page,
            page_size=page_size,
        )

    def get_user(self, user_id: uuid.UUID) -> User:
        user = self.users.get(user_id)
        if user is None:
            raise UserNotFoundError("User not found")
        return user

    def user_activity_counts(self, user: User) -> dict:
        orders_count = 0
        payments_count = 0
        if user.buyer_profile is not None:
            orders_count = self.orders.count_by_buyer(user.buyer_profile.id)
            payments_count = self.payments.count_by_buyer(user.buyer_profile.id)
        elif user.seller_profile is not None:
            orders_count = self.orders.count_by_farmer(user.seller_profile.id)

        ratings = self.ratings.list_for_user(user.id)
        average_rating = sum(r.rating for r in ratings) / len(ratings) if ratings else None
        return {
            "orders_count": orders_count,
            "payments_count": payments_count,
            "ratings_count": len(ratings),
            "average_rating": average_rating,
        }

    def set_user_status(self, user_id: uuid.UUID, payload: UserStatusUpdate) -> User:
        user = self.get_user(user_id)
        user.status = payload.status
        user.status_reason = payload.reason
        user.is_active = payload.status == UserAccountStatus.ACTIVE
        self.db.commit()
        return user

    def search(self, q: str) -> AdminSearchResult:
        # Phase 25: no driver results while driver/logistics is off — there's
        # no live driver surface left for a search hit to lead an admin to.
        driver_logistics_enabled = get_settings().driver_logistics_enabled
        return AdminSearchResult(
            users=[
                SearchUserItem(id=u.id, full_name=u.full_name, phone=u.phone, role=u.role)
                for u in self.search_repo.search_users(q)
            ],
            orders=[
                SearchOrderItem(id=o.id, order_number=o.order_number, status=o.status)
                for o in self.search_repo.search_orders(q)
            ],
            products=[
                SearchProductItem(id=p.id, name=p.name, slug=p.slug)
                for p in self.search_repo.search_products(q)
            ],
            farmers=[
                SearchFarmerItem(id=f.id, business_name=f.business_name)
                for f in self.search_repo.search_farmers(q)
            ],
            drivers=(
                [
                    SearchDriverItem(id=d.id, full_name=d.user.full_name, phone=d.user.phone)
                    for d in self.search_repo.search_drivers(q)
                ]
                if driver_logistics_enabled
                else []
            ),
            payments=[
                SearchPaymentItem(
                    id=p.id,
                    provider_transaction_id=p.provider_transaction_id,
                    amount=float(p.amount),
                    status=p.status,
                )
                for p in self.search_repo.search_payments(q)
            ],
        )
