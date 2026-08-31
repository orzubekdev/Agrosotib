"""Demand/GMV forecasting (Phase 19 spec §56-59). `AI_DEMAND_MODEL` (spec
§58) is explicitly optional ("Agar ML mavjud bo'lsa") — no ML model exists
in this build (see `ai_provider.py`'s module docstring), so every forecast
here *is* the spec §59 fallback: a simple moving average over the trailing
window, extended flat across the requested horizon. `model_name` in the
response is always `"moving_average"` (spec §133's model-versioning ask —
kept as a literal string rather than a database-backed model registry,
since there is exactly one method and it has no training run to version).
"""

from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy.orm import Session

from app.repositories.analytics_repository import AnalyticsRepository
from app.schemas.forecast import ForecastPoint, ForecastRead

_TRAILING_WINDOW_DAYS = 14
_MODEL_NAME = "moving_average"
_MODEL_VERSION = "v1"


def _confidence(*, horizon_days: int, sample_size: int) -> float:
    """Deliberately simple penalties (spec §132 just wants *some* visible
    uncertainty signal, not a statistically fitted interval): confidence
    drops for a longer horizon and for a thinner trailing sample."""
    horizon_penalty = 0.05 * max(0, horizon_days - 7)
    sample_penalty = 0.2 if sample_size < 7 else 0
    return round(max(0.3, 0.9 - horizon_penalty - sample_penalty), 2)


class ForecastService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = AnalyticsRepository(db)

    def forecast_gmv(self, *, horizon_days: int) -> ForecastRead:
        today = date.today()
        window_from = today - timedelta(days=_TRAILING_WINDOW_DAYS)
        window_to = today - timedelta(days=1)
        daily = self.repo.daily_order_stats(window_from, window_to)

        values = [Decimal(str(day["gmv"])) for day in daily.values()]
        average = (sum(values) / len(values)) if values else Decimal("0")

        points = [
            ForecastPoint(date=(today + timedelta(days=i)).isoformat(), value=float(average))
            for i in range(1, horizon_days + 1)
        ]
        return ForecastRead(
            target="gmv",
            model_name=_MODEL_NAME,
            model_version=_MODEL_VERSION,
            horizon_days=horizon_days,
            confidence=_confidence(horizon_days=horizon_days, sample_size=len(values)),
            points=points,
        )

    def forecast_orders(self, *, horizon_days: int) -> ForecastRead:
        today = date.today()
        window_from = today - timedelta(days=_TRAILING_WINDOW_DAYS)
        window_to = today - timedelta(days=1)
        daily = self.repo.daily_order_stats(window_from, window_to)

        counts = [day["orders"] for day in daily.values()]
        average = (sum(counts) / len(counts)) if counts else 0.0

        points = [
            ForecastPoint(date=(today + timedelta(days=i)).isoformat(), value=round(average, 2))
            for i in range(1, horizon_days + 1)
        ]
        return ForecastRead(
            target="orders",
            model_name=_MODEL_NAME,
            model_version=_MODEL_VERSION,
            horizon_days=horizon_days,
            confidence=_confidence(horizon_days=horizon_days, sample_size=len(counts)),
            points=points,
        )
