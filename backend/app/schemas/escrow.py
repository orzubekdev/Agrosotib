import uuid
from datetime import datetime

from app.models.enums import EscrowStatus
from app.schemas.base import ORMBase


class EscrowRead(ORMBase):
    id: uuid.UUID
    order_id: uuid.UUID
    payment_id: uuid.UUID
    amount: float
    currency: str
    status: EscrowStatus
    release_at: datetime | None
    released_at: datetime | None
    created_at: datetime
