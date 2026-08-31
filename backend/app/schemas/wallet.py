import uuid
from datetime import datetime

from app.models.enums import WalletBalanceField, WalletOwnerType
from app.schemas.base import ORMBase


class WalletRead(ORMBase):
    id: uuid.UUID
    owner_type: WalletOwnerType
    currency: str
    available_balance: float
    pending_balance: float
    updated_at: datetime


class WalletTransactionRead(ORMBase):
    id: uuid.UUID
    balance_field: WalletBalanceField
    amount: float
    balance_before: float
    balance_after: float
    description: str | None
    created_at: datetime
