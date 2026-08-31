import uuid
from datetime import datetime

from app.schemas.base import ORMBase


class StockAlertRead(ORMBase):
    id: uuid.UUID
    product_id: uuid.UUID
    created_at: datetime
    notified_at: datetime | None
