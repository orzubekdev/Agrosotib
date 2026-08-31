import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.models.enums import PayoutStatus, WalletOwnerType
from app.schemas.base import ORMBase


class PayoutRequestCreate(BaseModel):
    amount: float = Field(..., gt=0)
    destination: str = Field(..., min_length=3, max_length=255)


class PayoutFailRequest(BaseModel):
    reason: str = Field(..., min_length=1, max_length=255)


class PayoutRead(ORMBase):
    id: uuid.UUID
    owner_type: WalletOwnerType
    amount: float
    currency: str
    destination: str
    status: PayoutStatus
    failed_reason: str | None
    processed_at: datetime | None
    created_at: datetime
