import uuid
from datetime import datetime

from app.models.enums import OutboxStatus
from app.schemas.base import ORMBase


class OrderEventRead(ORMBase):
    id: uuid.UUID
    order_id: uuid.UUID
    event_type: str
    actor_id: uuid.UUID | None
    payload: dict
    created_at: datetime


class FailedOutboxEventRead(ORMBase):
    id: uuid.UUID
    event_type: str
    aggregate_type: str
    aggregate_id: uuid.UUID
    payload: dict
    status: OutboxStatus
    attempts: int
    last_error: str | None
    created_at: datetime
    available_at: datetime
