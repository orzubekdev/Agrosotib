from sqlalchemy import Boolean, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDMixin


class Region(UUIDMixin, TimestampMixin, Base):
    """Uzbekistan's administrative regions (viloyat + Toshkent shahri +
    Qoraqalpog'iston), seeded once by this migration (spec §26 — "Database
    region-based architecture bilan ishlasin"). There is no polygon/GIS
    boundary data behind this — `RegionResolver` assigns an `Address` to a
    region by matching its free-text `city`/`district` against `name`/
    `aliases`, a deliberately pragmatic heuristic rather than a real
    geocoding pipeline (out of scope for this phase). Addresses that don't
    match any known region stay `region_id IS NULL` and are grouped under
    an explicit "Noma'lum" bucket in region analytics rather than silently
    dropped."""

    __tablename__ = "regions"

    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    code: Mapped[str] = mapped_column(String(10), unique=True, nullable=False)
    # Alternate spellings/city names that resolve to this region (jsonb-free
    # simple comma-separated text is enough here — never queried
    # structurally, only scanned once per address resolution).
    aliases: Mapped[str | None] = mapped_column(String(500))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
