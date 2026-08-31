from pydantic import BaseModel


class ForecastPoint(BaseModel):
    date: str
    value: float


class ForecastRead(BaseModel):
    target: str
    model_name: str
    model_version: str
    horizon_days: int
    # Spec §132 — a bare "0.9" is the deliberately simple confidence
    # penalty described in ForecastService, not a statistically fitted
    # interval; still real, non-fabricated uncertainty signal, not a
    # hardcoded constant on every response.
    confidence: float
    points: list[ForecastPoint]


class PriceRecommendationRead(BaseModel):
    product_id: str | None
    recommended_price: float
    current_price: float | None
    reasoning: str
    model_name: str
