"""A documentation-as-data table (spec §92-93) — not read by any business
logic, only by the admin `GET /admin/analytics/metrics-dictionary` endpoint.
Exists so "what does GMV actually mean here, and where does the number come
from" has one canonical, in-product answer instead of living only in
docstrings scattered across `analytics_service.py`."""

from sqlalchemy import String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDMixin


class MetricDefinition(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "metrics_dictionary"

    metric_name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    formula: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(String(200), nullable=False)
    owner: Mapped[str] = mapped_column(String(100), nullable=False)
