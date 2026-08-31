import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.models.base import Base, UUIDMixin


class AIQueryLog(UUIDMixin, Base):
    """Spec §99 — every AI-assistant/forecast/price-recommendation call is
    logged: category, the query itself, the response, latency, which
    "model" answered (see `app/services/ai_provider.py` — always
    `"rule_based_fallback"` in this build, since no real LLM is wired up;
    kept as a free-text column so a future real provider needs no schema
    change), and cost (always 0 for the fallback). `query_text`/
    `response_text` are masked by the caller before this row is written
    (spec §99's "sensitive data masked") — this table never receives raw
    PII, not because a masking step runs here.
    """

    __tablename__ = "ai_query_logs"

    admin_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("admin_users.id", ondelete="SET NULL")
    )
    category: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    query_text: Mapped[str] = mapped_column(Text, nullable=False)
    response_text: Mapped[str] = mapped_column(Text, nullable=False)
    model_name: Mapped[str] = mapped_column(String(100), nullable=False)
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    cost: Mapped[float] = mapped_column(Numeric(10, 4), nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    admin_user: Mapped["AdminUser | None"] = relationship()
