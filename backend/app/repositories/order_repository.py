import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import joinedload, selectinload

from app.models.delivery import DeliveryRequest
from app.models.enums import DeliveryRequestStatus, OrderStatus, PaymentStatus
from app.models.order import Order, OrderItem, OrderStatusHistory
from app.models.payment import Payment
from app.repositories.base import BaseRepository

_TERMINAL_STATUSES = (OrderStatus.COMPLETED, OrderStatus.CANCELLED)

_DETAIL_OPTIONS = (
    selectinload(Order.items),
    selectinload(Order.status_history),
    joinedload(Order.pickup_address),
    joinedload(Order.delivery_address),
    joinedload(Order.farmer),
    joinedload(Order.buyer),
)


class OrderRepository(BaseRepository[Order]):
    model = Order

    def get_with_items(self, order_id: uuid.UUID) -> Order | None:
        stmt = select(Order).where(Order.id == order_id).options(selectinload(Order.items))
        return self.db.scalars(stmt).first()

    def count_active(self) -> int:
        """Anything not COMPLETED/CANCELLED — admin realtime dashboard
        (Phase 9 spec §49)."""
        return (
            self.db.scalar(
                select(func.count())
                .select_from(Order)
                .where(Order.status.not_in(_TERMINAL_STATUSES))
            )
            or 0
        )

    def get_with_detail(self, order_id: uuid.UUID) -> Order | None:
        """Everything an order detail response needs in one query — no N+1
        on items/status_history/addresses/farmer/buyer (Phase 7 spec §49)."""
        stmt = select(Order).where(Order.id == order_id).options(*_DETAIL_OPTIONS)
        return self.db.scalars(stmt).first()

    def list_admin_paginated(
        self,
        *,
        status: OrderStatus | None = None,
        buyer_id: uuid.UUID | None = None,
        farmer_id: uuid.UUID | None = None,
        payment_status: PaymentStatus | None = None,
        delivery_status: DeliveryRequestStatus | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        search: str | None = None,
        page: int,
        page_size: int,
    ) -> tuple[list[Order], int]:
        """Admin order management (spec §19) — `search` matches order_number.
        `payment_status` filters via a join against the *latest* payment
        attempt per order (an order can have more than one Payment row
        across retries, e.g. a FAILED one followed by a PAID one), same
        "join then filter" shape `search()`/other admin list methods in this
        codebase already use rather than a correlated subquery."""
        stmt = select(Order).options(joinedload(Order.buyer), joinedload(Order.farmer))
        if payment_status is not None:
            stmt = stmt.join(Payment, Payment.order_id == Order.id).where(
                Payment.status == payment_status
            )
        if delivery_status is not None:
            stmt = stmt.join(DeliveryRequest, DeliveryRequest.order_id == Order.id).where(
                DeliveryRequest.status == delivery_status
            )
        if status is not None:
            stmt = stmt.where(Order.status == status)
        if buyer_id is not None:
            stmt = stmt.where(Order.buyer_id == buyer_id)
        if farmer_id is not None:
            stmt = stmt.where(Order.farmer_id == farmer_id)
        if date_from is not None:
            stmt = stmt.where(func.date(Order.created_at) >= date_from)
        if date_to is not None:
            stmt = stmt.where(func.date(Order.created_at) <= date_to)
        if search:
            stmt = stmt.where(Order.order_number.ilike(f"%{search}%"))

        stmt = stmt.distinct()
        total = self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        items = list(
            self.db.scalars(
                stmt.order_by(Order.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            ).unique()
        )
        return items, total

    def get_owned_by_buyer(self, order_id: uuid.UUID, buyer_id: uuid.UUID) -> Order | None:
        stmt = (
            select(Order)
            .where(Order.id == order_id, Order.buyer_id == buyer_id)
            .options(*_DETAIL_OPTIONS)
        )
        return self.db.scalars(stmt).first()

    def get_owned_by_farmer(self, order_id: uuid.UUID, farmer_id: uuid.UUID) -> Order | None:
        stmt = (
            select(Order)
            .where(Order.id == order_id, Order.farmer_id == farmer_id)
            .options(*_DETAIL_OPTIONS)
        )
        return self.db.scalars(stmt).first()

    def list_by_group(self, order_group_id: uuid.UUID) -> list[Order]:
        return list(
            self.db.scalars(
                select(Order)
                .where(Order.order_group_id == order_group_id)
                .options(selectinload(Order.items))
                .order_by(Order.created_at)
            )
        )

    def list_by_buyer(self, buyer_id: uuid.UUID) -> list[Order]:
        return list(self.db.scalars(select(Order).where(Order.buyer_id == buyer_id)))

    def list_by_farmer(self, farmer_id: uuid.UUID) -> list[Order]:
        return list(self.db.scalars(select(Order).where(Order.farmer_id == farmer_id)))

    def list_for_buyer_paginated(
        self,
        buyer_id: uuid.UUID,
        *,
        status: OrderStatus | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        farmer_id: uuid.UUID | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Order], int]:
        base = select(Order).where(Order.buyer_id == buyer_id)
        base = _apply_common_filters(base, status=status, date_from=date_from, date_to=date_to)
        if farmer_id is not None:
            base = base.where(Order.farmer_id == farmer_id)

        total = self.db.scalar(select(func.count()).select_from(base.subquery())) or 0
        items = list(
            self.db.scalars(
                base.options(selectinload(Order.items), joinedload(Order.farmer))
                .order_by(Order.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return items, total

    def list_for_farmer_paginated(
        self,
        farmer_id: uuid.UUID,
        *,
        status: OrderStatus | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Order], int]:
        base = select(Order).where(Order.farmer_id == farmer_id)
        base = _apply_common_filters(base, status=status, date_from=date_from, date_to=date_to)

        total = self.db.scalar(select(func.count()).select_from(base.subquery())) or 0
        items = list(
            self.db.scalars(
                base.options(selectinload(Order.items), joinedload(Order.buyer))
                .order_by(Order.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return items, total

    def count_by_farmer(self, farmer_id: uuid.UUID, *, status: OrderStatus | None = None) -> int:
        stmt = select(func.count()).select_from(Order).where(Order.farmer_id == farmer_id)
        if status is not None:
            stmt = stmt.where(Order.status == status)
        return self.db.scalar(stmt) or 0

    def count_pending_by_farmer(self, farmer_id: uuid.UUID) -> int:
        stmt = (
            select(func.count())
            .select_from(Order)
            .where(Order.farmer_id == farmer_id, Order.status.not_in(_TERMINAL_STATUSES))
        )
        return self.db.scalar(stmt) or 0

    def sum_subtotal_by_farmer(self, farmer_id: uuid.UUID, *, status: OrderStatus) -> Decimal:
        stmt = select(func.coalesce(func.sum(Order.subtotal), 0)).where(
            Order.farmer_id == farmer_id, Order.status == status
        )
        return self.db.scalar(stmt) or Decimal("0")

    def count_by_buyer(self, buyer_id: uuid.UUID, *, status: OrderStatus | None = None) -> int:
        stmt = select(func.count()).select_from(Order).where(Order.buyer_id == buyer_id)
        if status is not None:
            stmt = stmt.where(Order.status == status)
        return self.db.scalar(stmt) or 0

    def count_pending_by_buyer(self, buyer_id: uuid.UUID) -> int:
        stmt = (
            select(func.count())
            .select_from(Order)
            .where(Order.buyer_id == buyer_id, Order.status.not_in(_TERMINAL_STATUSES))
        )
        return self.db.scalar(stmt) or 0

    def sum_total_amount_by_buyer(self, buyer_id: uuid.UUID, *, status: OrderStatus) -> Decimal:
        """Buyer-side spend uses total_amount (what they actually paid,
        including delivery fee) — not subtotal, which is the farmer's
        product-only revenue (sum_subtotal_by_farmer above)."""
        stmt = select(func.coalesce(func.sum(Order.total_amount), 0)).where(
            Order.buyer_id == buyer_id, Order.status == status
        )
        return self.db.scalar(stmt) or Decimal("0")

    def order_number_exists(self, order_number: str) -> bool:
        return (
            self.db.scalar(select(Order.id).where(Order.order_number == order_number)) is not None
        )


def _apply_common_filters(
    stmt, *, status: OrderStatus | None, date_from: date | None, date_to: date | None
):
    if status is not None:
        stmt = stmt.where(Order.status == status)
    if date_from is not None:
        stmt = stmt.where(Order.created_at >= date_from)
    if date_to is not None:
        stmt = stmt.where(Order.created_at <= date_to)
    return stmt


class OrderItemRepository(BaseRepository[OrderItem]):
    model = OrderItem

    def count_by_product(self, product_id: uuid.UUID) -> int:
        """Used by ProductService to decide hard-delete vs deactivate — a
        product referenced by past order history is never hard-deleted
        (Phase 6 spec §23, mirrors FarmService's count_by_farm)."""
        return (
            self.db.scalar(
                select(func.count())
                .select_from(OrderItem)
                .where(OrderItem.product_id == product_id)
            )
            or 0
        )


class OrderStatusHistoryRepository(BaseRepository[OrderStatusHistory]):
    model = OrderStatusHistory

    def list_by_order(self, order_id: uuid.UUID) -> list[OrderStatusHistory]:
        return list(
            self.db.scalars(
                select(OrderStatusHistory)
                .where(OrderStatusHistory.order_id == order_id)
                .order_by(OrderStatusHistory.created_at)
            )
        )
