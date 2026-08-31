import uuid
from datetime import datetime

from app.models.enums import PaymentMethod, PaymentProviderName, PaymentStatus
from app.schemas.base import ORMBase


class PaymentRead(ORMBase):
    id: uuid.UUID
    order_id: uuid.UUID
    order_group_id: uuid.UUID | None
    amount: float
    currency: str
    provider: PaymentProviderName
    payment_method: PaymentMethod
    provider_transaction_id: str | None
    status: PaymentStatus
    refunded_amount: float
    paid_at: datetime | None
    failed_at: datetime | None
    created_at: datetime


class PaymentAttemptRead(ORMBase):
    id: uuid.UUID
    attempt_number: int
    provider: PaymentProviderName
    provider_payment_id: str | None
    amount: float
    currency: str
    status: PaymentStatus
    error_code: str | None
    error_message: str | None
    created_at: datetime
