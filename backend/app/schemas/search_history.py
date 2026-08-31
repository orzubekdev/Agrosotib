import uuid
from datetime import datetime

from app.schemas.base import ORMBase


class SearchHistoryRead(ORMBase):
    id: uuid.UUID
    query: str
    created_at: datetime
