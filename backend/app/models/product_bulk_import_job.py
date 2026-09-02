"""Farmer CSV bulk product import (spec §62-64) — a dedicated, user-facing
job record distinct from the generic `BackgroundJob` (Phase 11's periodic-
task run-log): this one carries a per-row error report a farmer can act on,
not just a pass/fail. Queued via Celery for large files (spec §64: "1000+
product: background job"), processed by `app/workers/product_import_worker.py`.
"""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, Integer, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.models.base import Base, UUIDMixin
from app.models.enums import BulkImportStatus


class ProductBulkImportJob(UUIDMixin, Base):
    __tablename__ = "product_bulk_import_jobs"

    farmer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("seller_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    file_url: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[BulkImportStatus] = mapped_column(
        Enum(BulkImportStatus, name="bulk_import_status"),
        nullable=False,
        default=BulkImportStatus.QUEUED,
        index=True,
    )
    total_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    success_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # [{"row": 3, "errors": ["price: must be positive"]}, ...] — spec §63's
    # "error rows: error report," kept structured rather than one giant
    # string so the frontend can render it as a table.
    errors: Mapped[list | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    farmer: Mapped["SellerProfile"] = relationship()
