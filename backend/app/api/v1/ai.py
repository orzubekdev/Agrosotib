"""AI endpoints (Phase 19 spec §118) — recommendations/forecast/price-
recommendation/admin-query. Every one of these is real, working, and
non-AI under the hood (see `app/services/ai_provider.py`'s module
docstring) — "AI unavailable" isn't a code path here, it's simply this
build's only mode, exactly matching spec §59/§135's own fallback
requirement. Rate-limited per spec §98; the admin-query endpoint is
additionally READ-only and permission-gated (`ai.read`, spec §95) — it can
never mutate anything, so there is no "confirm this action" step to build.
"""

import redis
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.dependencies import (
    require_active_buyer,
    require_approved_farmer,
    require_permission,
)
from app.core.exceptions import AiRateLimitError
from app.core.redis import get_redis
from app.models.buyer import BuyerProfile
from app.models.farmer import FarmerProfile
from app.models.user import User
from app.schemas.ai import (
    AIAdminQueryRequest,
    AIAdminQueryResponse,
    AIForecastRequest,
    AIPriceRecommendationRequest,
    AIRecommendationRequest,
    AIRecommendationResponse,
)
from app.schemas.forecast import ForecastRead, PriceRecommendationRead
from app.services.ai_assistant_service import AIAssistantService
from app.services.forecast_service import ForecastService
from app.services.price_intelligence_service import PriceIntelligenceService
from app.services.rate_limit_service import RateLimitService
from app.services.recommendation_service import RecommendationService

router = APIRouter(prefix="/ai", tags=["ai"])

_require_ai_read = require_permission("ai.read")


def _check_rate_limit(redis_client: redis.Redis, key: str) -> None:
    settings = get_settings()
    if not RateLimitService(redis_client).hit(
        f"ai_rl:{key}", limit=settings.ai_rate_limit_per_minute, window_seconds=60
    ):
        raise AiRateLimitError("Too many AI requests — try again shortly")


@router.post(
    "/recommendations", response_model=AIRecommendationResponse, summary="Product/farmer picks"
)
def recommendations(
    payload: AIRecommendationRequest,
    buyer: BuyerProfile = Depends(require_active_buyer),
    db: Session = Depends(get_db),
    redis_client: redis.Redis = Depends(get_redis),
) -> AIRecommendationResponse:
    _check_rate_limit(redis_client, str(buyer.id))
    service = RecommendationService(db)
    return AIRecommendationResponse(
        products=service.recommend_products_for_buyer(buyer.id, limit=payload.limit),
        farmers=service.recommend_farmers_for_buyer(buyer.id, limit=min(payload.limit, 10)),
    )


@router.post("/forecast", response_model=ForecastRead, summary="GMV/orders forecast")
def forecast(
    payload: AIForecastRequest,
    _admin: User = Depends(_require_ai_read),
    db: Session = Depends(get_db),
    redis_client: redis.Redis = Depends(get_redis),
) -> ForecastRead:
    _check_rate_limit(redis_client, "admin_forecast")
    service = ForecastService(db)
    if payload.target == "gmv":
        return service.forecast_gmv(horizon_days=payload.horizon_days)
    return service.forecast_orders(horizon_days=payload.horizon_days)


@router.post(
    "/price-recommendation",
    response_model=PriceRecommendationRead,
    summary="Suggested price for my product",
    responses={404: {"description": "PRODUCT_NOT_FOUND"}},
)
def price_recommendation(
    payload: AIPriceRecommendationRequest,
    farmer: FarmerProfile = Depends(require_approved_farmer),
    db: Session = Depends(get_db),
    redis_client: redis.Redis = Depends(get_redis),
) -> PriceRecommendationRead:
    _check_rate_limit(redis_client, str(farmer.id))
    return PriceIntelligenceService(db).recommend(payload.product_id)


@router.post(
    "/admin-query",
    response_model=AIAdminQueryResponse,
    summary="Ask the admin assistant a question (read-only)",
)
def admin_query(
    payload: AIAdminQueryRequest,
    admin: User = Depends(_require_ai_read),
    db: Session = Depends(get_db),
    redis_client: redis.Redis = Depends(get_redis),
) -> AIAdminQueryResponse:
    _check_rate_limit(redis_client, str(admin.id))
    answer = AIAssistantService(db).ask(payload.question, admin_user_id=admin.id)
    return AIAdminQueryResponse(answer=answer)
