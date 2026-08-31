"""Farmer self-service analytics (spec §75) — scoped to `current_farmer`
(spec §88: FARMER sees only their own sales)."""

from datetime import date, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_farmer_profile
from app.models.farmer import FarmerProfile
from app.schemas.analytics import FarmerAnalyticsRead, FarmerProductAnalyticsItem
from app.services.analytics_service import AnalyticsService

router = APIRouter(prefix="/farmer/analytics", tags=["farmer"])


def get_analytics_service(db: Session = Depends(get_db)) -> AnalyticsService:
    return AnalyticsService(db)


def _default_range(date_from: date | None, date_to: date | None) -> tuple[date, date]:
    today = date.today()
    return date_from or (today - timedelta(days=30)), date_to or today


@router.get("", response_model=FarmerAnalyticsRead, summary="My sales overview")
def overview(
    date_from: date | None = None,
    date_to: date | None = None,
    farmer: FarmerProfile = Depends(get_current_farmer_profile),
    service: AnalyticsService = Depends(get_analytics_service),
) -> FarmerAnalyticsRead:
    d_from, d_to = _default_range(date_from, date_to)
    return service.farmer(d_from, d_to, farmer_id=farmer.id)


@router.get("/sales", response_model=FarmerAnalyticsRead, summary="My sales (explicit path)")
def sales(
    date_from: date | None = None,
    date_to: date | None = None,
    farmer: FarmerProfile = Depends(get_current_farmer_profile),
    service: AnalyticsService = Depends(get_analytics_service),
) -> FarmerAnalyticsRead:
    d_from, d_to = _default_range(date_from, date_to)
    return service.farmer(d_from, d_to, farmer_id=farmer.id)


@router.get(
    "/products",
    response_model=list[FarmerProductAnalyticsItem],
    summary="Per-product views/orders/revenue (spec §18)",
)
def products(
    date_from: date | None = None,
    date_to: date | None = None,
    farmer: FarmerProfile = Depends(get_current_farmer_profile),
    service: AnalyticsService = Depends(get_analytics_service),
) -> list[FarmerProductAnalyticsItem]:
    d_from, d_to = _default_range(date_from, date_to)
    return service.farmer_products(farmer.id, d_from, d_to)


@router.get(
    "/orders", response_model=FarmerAnalyticsRead, summary="My order stats (alias of overview)"
)
def orders(
    date_from: date | None = None,
    date_to: date | None = None,
    farmer: FarmerProfile = Depends(get_current_farmer_profile),
    service: AnalyticsService = Depends(get_analytics_service),
) -> FarmerAnalyticsRead:
    d_from, d_to = _default_range(date_from, date_to)
    return service.farmer(d_from, d_to, farmer_id=farmer.id)
