import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.models.enums import RefundReason, RefundStatus, RefundType
from app.schemas.base import ORMBase


class RefundRequestCreate(BaseModel):
    reason: RefundReason
    # None => full refund of whatever remains refundable on the payment.
    amount: float | None = Field(None, gt=0)
    order_item_id: uuid.UUID | None = None
    note: str | None = Field(None, max_length=500)


class RefundRejectRequest(BaseModel):
    note: str = Field(..., min_length=1, max_length=500)


class RefundRead(ORMBase):
    id: uuid.UUID
    order_id: uuid.UUID
    payment_id: uuid.UUID
    order_item_id: uuid.UUID | None
    type: RefundType
    reason: RefundReason
    amount: float
    currency: str
    status: RefundStatus
    admin_note: str | None
    reviewed_at: datetime | None
    refunded_at: datetime | None
    created_at: datetime
