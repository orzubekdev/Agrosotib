import uuid
from datetime import date, datetime

from pydantic import BaseModel, Field

from app.models.enums import OrderStatus, PaymentStatus, UserAccountStatus, UserRole
from app.schemas.base import ORMBase


class AdminDashboardRead(BaseModel):
    """Spec §5."""

    total_users: int
    total_farmers: int
    total_buyers: int
    total_drivers: int
    today_orders: int
    today_deliveries: int
    today_gmv: float
    today_revenue: float
    active_drivers: int
    active_deliveries: int
    pending_orders: int
    pending_payments: int
    pending_refunds: int
    pending_payouts: int


class AdminUserRead(ORMBase):
    id: uuid.UUID
    phone: str
    full_name: str | None
    role: UserRole | None
    is_active: bool
    is_verified: bool
    status: UserAccountStatus
    status_reason: str | None
    created_at: datetime


class AdminUserDetailRead(AdminUserRead):
    orders_count: int
    payments_count: int
    ratings_count: int
    average_rating: float | None


class UserStatusUpdate(BaseModel):
    status: UserAccountStatus
    reason: str | None = Field(None, max_length=500)


class AdminUserListFilters(BaseModel):
    role: UserRole | None = None
    status: UserAccountStatus | None = None
    search: str | None = None
    created_after: date | None = None
    created_before: date | None = None


class SearchUserItem(BaseModel):
    id: uuid.UUID
    full_name: str | None
    phone: str
    role: UserRole | None


class SearchOrderItem(BaseModel):
    id: uuid.UUID
    order_number: str
    status: OrderStatus


class SearchProductItem(BaseModel):
    id: uuid.UUID
    name: str
    slug: str


class SearchFarmerItem(BaseModel):
    id: uuid.UUID
    business_name: str


class SearchDriverItem(BaseModel):
    id: uuid.UUID
    full_name: str | None
    phone: str


class SearchPaymentItem(BaseModel):
    id: uuid.UUID
    provider_transaction_id: str | None
    amount: float
    status: PaymentStatus


class AdminSearchResult(BaseModel):
    users: list[SearchUserItem]
    orders: list[SearchOrderItem]
    products: list[SearchProductItem]
    farmers: list[SearchFarmerItem]
    drivers: list[SearchDriverItem]
    payments: list[SearchPaymentItem]
