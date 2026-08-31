"""Buyer self-service analytics (spec §76) — genuinely new (Phase 11 never
built an admin-side per-buyer view to lean on, unlike driver/farmer), scoped
to `current_buyer` (spec §88: BUYER sees only their own analytics)."""

from datetime import date, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_buyer
from app.models.buyer import BuyerProfile
from app.schemas.analytics import BuyerAnalyticsRead
from app.services.analytics_service import AnalyticsService

router = APIRouter(prefix="/buyer/analytics", tags=["buyer"])


def get_analytics_service(db: Session = Depends(get_db)) -> AnalyticsService:
    return AnalyticsService(db)


def _default_range(date_from: date | None, date_to: date | None) -> tuple[date, date]:
    today = date.today()
    return date_from or (today - timedelta(days=30)), date_to or today


@router.get("", response_model=BuyerAnalyticsRead, summary="My spending overview")
def overview(
    date_from: date | None = None,
    date_to: date | None = None,
    buyer: BuyerProfile = Depends(require_buyer),
    service: AnalyticsService = Depends(get_analytics_service),
) -> BuyerAnalyticsRead:
    d_from, d_to = _default_range(date_from, date_to)
    return service.buyer_analytics(buyer.id, d_from, d_to)


@router.get("/orders", response_model=BuyerAnalyticsRead, summary="My orders (alias of overview)")
def orders(
    date_from: date | None = None,
    date_to: date | None = None,
    buyer: BuyerProfile = Depends(require_buyer),
    service: AnalyticsService = Depends(get_analytics_service),
) -> BuyerAnalyticsRead:
    d_from, d_to = _default_range(date_from, date_to)
    return service.buyer_analytics(buyer.id, d_from, d_to)


@router.get(
    "/spending", response_model=BuyerAnalyticsRead, summary="My spending (alias of overview)"
)
def spending(
    date_from: date | None = None,
    date_to: date | None = None,
    buyer: BuyerProfile = Depends(require_buyer),
    service: AnalyticsService = Depends(get_analytics_service),
) -> BuyerAnalyticsRead:
    d_from, d_to = _default_range(date_from, date_to)
    return service.buyer_analytics(buyer.id, d_from, d_to)
