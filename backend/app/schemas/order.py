import uuid
from datetime import datetime

from pydantic import BaseModel, field_validator

from app.models.enums import (
    CancellationReason,
    DeliveryMethod,
    OrderGroupStatus,
    OrderStatus,
    ProductUnit,
)
from app.schemas.address import AddressRead
from app.schemas.base import ORMBase
from app.schemas.product import FarmerSummary

# Reasons a buyer may give when cancelling their own order (spec §23).
BUYER_CANCELLATION_REASONS = frozenset(
    {
        CancellationReason.CUSTOMER_CHANGED_MIND,
        CancellationReason.FARMER_REQUEST,
        CancellationReason.PRODUCT_UNAVAILABLE,
        CancellationReason.DELIVERY_PROBLEM,
        CancellationReason.PAYMENT_FAILED,
        CancellationReason.OTHER,
    }
)
# Reasons a farmer may give when rejecting an order (spec §18).
FARMER_REJECTION_REASONS = frozenset(
    {
        CancellationReason.PRODUCT_UNAVAILABLE,
        CancellationReason.TOO_LARGE,
        CancellationReason.FARMER_BUSY,
        CancellationReason.PRICE_ERROR,
        CancellationReason.OTHER,
    }
)


class BuyerSummary(BaseModel):
    """What a farmer is allowed to see about the buyer on their order —
    company identity, not personal contact details (spec §25)."""

    id: uuid.UUID
    company_name: str


class OrderItemRead(ORMBase):
    id: uuid.UUID
    product_id: uuid.UUID | None
    product_name_snapshot: str
    unit_price: float
    quantity: float
    unit: ProductUnit
    total_price: float


class OrderStatusHistoryRead(ORMBase):
    old_status: OrderStatus | None
    new_status: OrderStatus
    note: str | None
    created_at: datetime


class BuyerOrderRead(BaseModel):
    """Buyer's own view of one split order — never includes the farmer's
    phone/exact location (only the public-safe FarmerSummary, spec §24)."""

    id: uuid.UUID
    order_group_id: uuid.UUID
    order_number: str
    status: OrderStatus
    farmer: FarmerSummary
    items: list[OrderItemRead]
    subtotal: float
    delivery_fee: float
    platform_fee: float
    total_amount: float
    currency: str
    delivery_method: DeliveryMethod
    pickup_address: AddressRead
    delivery_address: AddressRead | None
    buyer_note: str | None
    cancellation_reason: CancellationReason | None
    status_history: list[OrderStatusHistoryRead]
    created_at: datetime
    confirmed_at: datetime | None
    cancelled_at: datetime | None
    completed_at: datetime | None


class BuyerOrderListItem(BaseModel):
    id: uuid.UUID
    order_group_id: uuid.UUID
    order_number: str
    status: OrderStatus
    farmer: FarmerSummary
    items_count: int
    total_amount: float
    currency: str
    delivery_method: DeliveryMethod
    created_at: datetime


class FarmerOrderRead(BaseModel):
    """Farmer's own view — buyer info is limited to company identity, no
    personal contact details beyond what's needed to fulfil (spec §25)."""

    id: uuid.UUID
    order_group_id: uuid.UUID
    order_number: str
    status: OrderStatus
    buyer: BuyerSummary
    items: list[OrderItemRead]
    subtotal: float
    delivery_fee: float
    platform_fee: float
    total_amount: float
    currency: str
    delivery_method: DeliveryMethod
    delivery_address: AddressRead | None
    buyer_note: str | None
    farmer_note: str | None
    cancellation_reason: CancellationReason | None
    status_history: list[OrderStatusHistoryRead]
    created_at: datetime
    confirmed_at: datetime | None
    cancelled_at: datetime | None
    completed_at: datetime | None


class FarmerOrderListItem(BaseModel):
    id: uuid.UUID
    order_group_id: uuid.UUID
    order_number: str
    status: OrderStatus
    buyer: BuyerSummary
    items_count: int
    total_amount: float
    currency: str
    delivery_method: DeliveryMethod
    created_at: datetime


class OrderGroupOrderSummary(BaseModel):
    id: uuid.UUID
    order_number: str
    farmer: FarmerSummary
    status: OrderStatus
    total_amount: float


class OrderGroupRead(BaseModel):
    id: uuid.UUID
    group_number: str
    status: OrderGroupStatus
    subtotal: float
    delivery_fee: float
    platform_fee: float
    total_amount: float
    currency: str
    orders: list[OrderGroupOrderSummary]
    created_at: datetime
    updated_at: datetime


class AdminOrderListItem(BaseModel):
    """Admin order list (Phase 11 spec §19) — full visibility, unlike the
    buyer/farmer-scoped list items above."""

    id: uuid.UUID
    order_group_id: uuid.UUID
    order_number: str
    status: OrderStatus
    buyer_company_name: str
    farmer_business_name: str
    total_amount: float
    currency: str
    delivery_method: DeliveryMethod
    created_at: datetime


class AdminOrderRead(BaseModel):
    """Admin order detail (spec §20) — buyer, farmer, items, delivery,
    payment status, and the full status timeline in one response."""

    id: uuid.UUID
    order_group_id: uuid.UUID
    order_number: str
    status: OrderStatus
    buyer_id: uuid.UUID
    buyer_company_name: str
    farmer_id: uuid.UUID
    farmer_business_name: str
    items: list[OrderItemRead]
    subtotal: float
    delivery_fee: float
    platform_fee: float
    total_amount: float
    currency: str
    delivery_method: DeliveryMethod
    pickup_address: AddressRead
    delivery_address: AddressRead | None
    buyer_note: str | None
    farmer_note: str | None
    cancellation_reason: CancellationReason | None
    status_history: list[OrderStatusHistoryRead]
    payment_status: str | None
    delivery_status: str | None
    driver_id: uuid.UUID | None
    created_at: datetime
    confirmed_at: datetime | None
    cancelled_at: datetime | None
    completed_at: datetime | None


class OrderCancelRequest(BaseModel):
    reason: CancellationReason
    note: str | None = None

    @field_validator("reason")
    @classmethod
    def must_be_a_buyer_reason(cls, v: CancellationReason) -> CancellationReason:
        if v not in BUYER_CANCELLATION_REASONS:
            raise ValueError(f"{v} is not a valid buyer cancellation reason")
        return v


class PickupCodeConfirmRequest(BaseModel):
    """Farmer enters the code the buyer shows them in person (spec §69-70)."""

    pickup_code: str


class OrderRejectRequest(BaseModel):
    reason: CancellationReason
    note: str | None = None

    @field_validator("reason")
    @classmethod
    def must_be_a_farmer_reason(cls, v: CancellationReason) -> CancellationReason:
        if v not in FARMER_REJECTION_REASONS:
            raise ValueError(f"{v} is not a valid farmer rejection reason")
        return v
