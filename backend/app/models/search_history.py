import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.models.base import Base, UUIDMixin


class SearchHistory(UUIDMixin, Base):
    """Buyer's marketplace search queries (Phase 12 spec §7) — table name
    `buyer_search_history` per spec, one row per logged search."""

    __tablename__ = "buyer_search_history"
    __table_args__ = (Index("ix_buyer_search_history_buyer_created", "buyer_id", "created_at"),)

    buyer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("buyer_profiles.id", ondelete="CASCADE"), nullable=False
    )
    query: Mapped[str] = mapped_column(String(255), nullable=False)
    # Phase 19 spec §80-82 — zero-result search insight ("qaysi productlar
    # ko'p qidirilib topilmayotgani"). Nullable so pre-Phase-19 rows (result
    # count was never recorded) don't need a backfill to stay valid.
    result_count: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    buyer: Mapped["BuyerProfile"] = relationship()
