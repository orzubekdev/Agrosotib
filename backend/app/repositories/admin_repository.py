"""Dashboard counts + global search (Phase 11 spec §5-6, §47) — kept as its
own repository rather than adding one-off count methods to every domain
repository, since these queries only ever exist to feed the admin dashboard/
search and don't belong to any single domain's normal read path."""

from datetime import date

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.delivery import DeliveryRequest
from app.models.driver import DriverProfile
from app.models.enums import (
    DeliveryRequestStatus,
    DriverStatus,
    OrderStatus,
    PaymentStatus,
    PayoutStatus,
    RefundStatus,
    UserRole,
)
from app.models.farmer import SellerProfile
from app.models.order import Order
from app.models.payment import Payment
from app.models.payout import Payout
from app.models.product import Product
from app.models.refund import Refund
from app.models.user import User


class AdminDashboardRepository:
    def __init__(self, db: Session):
        self.db = db

    def total_users(self) -> int:
        return self.db.scalar(select(func.count()).select_from(User)) or 0

    def total_by_role(self, role: UserRole) -> int:
        return self.db.scalar(select(func.count()).select_from(User).where(User.role == role)) or 0

    def today_order_count(self, today: date) -> int:
        return (
            self.db.scalar(
                select(func.count()).select_from(Order).where(func.date(Order.created_at) == today)
            )
            or 0
        )

    def today_delivery_count(self, today: date) -> int:
        return (
            self.db.scalar(
                select(func.count())
                .select_from(DeliveryRequest)
                .where(func.date(DeliveryRequest.created_at) == today)
            )
            or 0
        )

    def active_drivers(self) -> int:
        return (
            self.db.scalar(
                select(func.count())
                .select_from(DriverProfile)
                .where(DriverProfile.status != DriverStatus.OFFLINE)
            )
            or 0
        )

    def active_deliveries(self) -> int:
        return (
            self.db.scalar(
                select(func.count())
                .select_from(DeliveryRequest)
                .where(
                    DeliveryRequest.status.not_in(
                        [DeliveryRequestStatus.DELIVERED, DeliveryRequestStatus.CANCELLED]
                    )
                )
            )
            or 0
        )

    def pending_orders(self) -> int:
        return (
            self.db.scalar(
                select(func.count()).select_from(Order).where(Order.status == OrderStatus.PENDING)
            )
            or 0
        )

    def pending_payments(self) -> int:
        return (
            self.db.scalar(
                select(func.count())
                .select_from(Payment)
                .where(Payment.status == PaymentStatus.PENDING)
            )
            or 0
        )

    def pending_refunds(self) -> int:
        return (
            self.db.scalar(
                select(func.count())
                .select_from(Refund)
                .where(Refund.status == RefundStatus.REFUND_PENDING)
            )
            or 0
        )

    def pending_payouts(self) -> int:
        return (
            self.db.scalar(
                select(func.count())
                .select_from(Payout)
                .where(Payout.status == PayoutStatus.PENDING)
            )
            or 0
        )


class AdminSearchRepository:
    """`GET /admin/search?q=` (spec §47) — a small, capped shortlist per
    entity type rather than one giant ranked result set; the admin panel UI
    groups results by type anyway."""

    def __init__(self, db: Session):
        self.db = db

    def search_users(self, q: str, *, limit: int = 10) -> list[User]:
        pattern = f"%{q}%"
        return list(
            self.db.scalars(
                select(User)
                .where(or_(User.full_name.ilike(pattern), User.phone.ilike(pattern)))
                .limit(limit)
            )
        )

    def search_orders(self, q: str, *, limit: int = 10) -> list[Order]:
        return list(
            self.db.scalars(select(Order).where(Order.order_number.ilike(f"%{q}%")).limit(limit))
        )

    def search_products(self, q: str, *, limit: int = 10) -> list[Product]:
        return list(
            self.db.scalars(select(Product).where(Product.name.ilike(f"%{q}%")).limit(limit))
        )

    def search_farmers(self, q: str, *, limit: int = 10) -> list[SellerProfile]:
        return list(
            self.db.scalars(
                select(SellerProfile)
                .where(SellerProfile.business_name.ilike(f"%{q}%"))
                .limit(limit)
            )
        )

    def search_drivers(self, q: str, *, limit: int = 10) -> list[DriverProfile]:
        pattern = f"%{q}%"
        return list(
            self.db.scalars(
                select(DriverProfile)
                .join(User, DriverProfile.user_id == User.id)
                .where(or_(User.full_name.ilike(pattern), User.phone.ilike(pattern)))
                .limit(limit)
            )
        )

    def search_payments(self, q: str, *, limit: int = 10) -> list[Payment]:
        return list(
            self.db.scalars(
                select(Payment).where(Payment.provider_transaction_id.ilike(f"%{q}%")).limit(limit)
            )
        )
