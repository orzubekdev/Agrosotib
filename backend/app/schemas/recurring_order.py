import uuid
from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.models.enums import RecurringOrderFrequency, RecurringOrderStatus
from app.schemas.base import ORMBase


class RecurringOrderCreate(BaseModel):
    product_id: uuid.UUID
    quantity: float = Field(..., gt=0)
    delivery_address_id: uuid.UUID | None = None
    frequency: RecurringOrderFrequency
    schedule_day: int = Field(..., ge=0)

    @field_validator("schedule_day")
    @classmethod
    def day_in_range(cls, v: int, info) -> int:
        frequency = info.data.get("frequency")
        if frequency == RecurringOrderFrequency.WEEKLY and v > 6:
            raise ValueError("schedule_day must be 0-6 (Mon-Sun) for WEEKLY")
        if frequency == RecurringOrderFrequency.MONTHLY and not (1 <= v <= 28):
            raise ValueError("schedule_day must be 1-28 for MONTHLY")
        return v


class RecurringOrderUpdate(BaseModel):
    status: RecurringOrderStatus | None = None
    quantity: float | None = Field(None, gt=0)


class RecurringOrderProductSummary(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    unit: str


class RecurringOrderRead(ORMBase):
    id: uuid.UUID
    buyer_id: uuid.UUID
    product_id: uuid.UUID
    product: RecurringOrderProductSummary
    quantity: float
    delivery_address_id: uuid.UUID | None
    frequency: RecurringOrderFrequency
    schedule_day: int | None
    status: RecurringOrderStatus
    next_run_at: datetime | None
    created_at: datetime
    updated_at: datetime
