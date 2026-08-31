import uuid
from datetime import datetime

from app.models.enums import BulkImportStatus
from app.schemas.base import ORMBase


class ProductBulkImportJobRead(ORMBase):
    id: uuid.UUID
    farmer_id: uuid.UUID
    status: BulkImportStatus
    total_rows: int
    success_count: int
    error_count: int
    errors: list[dict] | None
    created_at: datetime
    finished_at: datetime | None
