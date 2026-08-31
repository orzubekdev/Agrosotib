from datetime import date

from pydantic import BaseModel


class DriverPerformanceRead(BaseModel):
    """One driver's own performance over a date range (Phase 13 spec §52,
    §71) — distinct from `GET /admin/analytics/drivers` (Phase 11), which is
    a platform-wide aggregate across every driver, not filterable to one."""

    date_from: date
    date_to: date
    completed_deliveries: int
    acceptance_rate: float
    cancellation_rate: float
    average_rating: float
    average_delivery_seconds: float | None
    total_distance_km: float
    total_earnings: float
