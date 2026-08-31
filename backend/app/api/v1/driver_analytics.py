"""Driver self-service analytics (spec §74) — every endpoint is scoped to
`current_driver`, reusing the same services the admin analytics surface
uses, just called with the caller's own id instead of an admin-supplied
one (spec §88: DRIVER sees only their own performance)."""

from datetime import date, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_driver_profile
from app.models.driver import DriverProfile
from app.schemas.analytics import DriverEarningsPeriodRead
from app.schemas.driver_performance import DriverPerformanceRead
from app.services.driver_earnings_service import DriverEarningsService
from app.services.driver_performance_service import DriverPerformanceService

router = APIRouter(prefix="/driver/analytics", tags=["driver"])


def get_performance_service(db: Session = Depends(get_db)) -> DriverPerformanceService:
    return DriverPerformanceService(db)


def get_earnings_service(db: Session = Depends(get_db)) -> DriverEarningsService:
    return DriverEarningsService(db)


def _default_range(date_from: date | None, date_to: date | None) -> tuple[date, date]:
    today = date.today()
    return date_from or (today - timedelta(days=30)), date_to or today


@router.get("", response_model=DriverPerformanceRead, summary="My performance overview")
def overview(
    date_from: date | None = None,
    date_to: date | None = None,
    driver: DriverProfile = Depends(get_current_driver_profile),
    service: DriverPerformanceService = Depends(get_performance_service),
) -> DriverPerformanceRead:
    d_from, d_to = _default_range(date_from, date_to)
    return service.get(driver.id, d_from, d_to)


@router.get(
    "/performance", response_model=DriverPerformanceRead, summary="My performance (explicit path)"
)
def performance(
    date_from: date | None = None,
    date_to: date | None = None,
    driver: DriverProfile = Depends(get_current_driver_profile),
    service: DriverPerformanceService = Depends(get_performance_service),
) -> DriverPerformanceRead:
    d_from, d_to = _default_range(date_from, date_to)
    return service.get(driver.id, d_from, d_to)


@router.get(
    "/earnings",
    response_model=DriverEarningsPeriodRead,
    summary="My earnings — today/week/month/year/all-time (spec §16)",
)
def earnings(
    driver: DriverProfile = Depends(get_current_driver_profile),
    service: DriverEarningsService = Depends(get_earnings_service),
) -> DriverEarningsPeriodRead:
    return service.earnings_by_period(driver)


@router.get(
    "/deliveries",
    response_model=DriverPerformanceRead,
    summary="My delivery stats over a window (alias of the overview)",
)
def deliveries(
    date_from: date | None = None,
    date_to: date | None = None,
    driver: DriverProfile = Depends(get_current_driver_profile),
    service: DriverPerformanceService = Depends(get_performance_service),
) -> DriverPerformanceRead:
    d_from, d_to = _default_range(date_from, date_to)
    return service.get(driver.id, d_from, d_to)
