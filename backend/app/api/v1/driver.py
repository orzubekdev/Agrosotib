"""Driver's own profile, online/offline status, dashboard, and earnings
(Phase 8 spec §2-4, §38-39)."""

import redis
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_driver_profile
from app.core.redis import get_redis
from app.models.driver import DriverProfile
from app.models.enums import DriverStatus
from app.schemas.delivery import LocationUpdate
from app.schemas.driver import (
    DriverDashboardRead,
    DriverEarningsRead,
    DriverProfileRead,
    DriverProfileUpdate,
    DriverStatusUpdate,
)
from app.services.driver_earnings_service import DriverEarningsService
from app.services.driver_service import DriverService
from app.services.location_service import LocationService

router = APIRouter(prefix="/driver", tags=["driver"])


def get_driver_service(db: Session = Depends(get_db)) -> DriverService:
    return DriverService(db)


def get_earnings_service(db: Session = Depends(get_db)) -> DriverEarningsService:
    return DriverEarningsService(db)


def get_location_service(
    db: Session = Depends(get_db), redis_client: redis.Redis = Depends(get_redis)
) -> LocationService:
    return LocationService(db, redis_client)


def _to_profile_read(driver: DriverProfile) -> DriverProfileRead:
    return DriverProfileRead(
        id=driver.id,
        user_id=driver.user_id,
        full_name=driver.user.full_name,
        phone=driver.user.phone,
        license_number=driver.license_number,
        verification_status=driver.verification_status,
        status=driver.status,
        rating=float(driver.rating),
        total_deliveries=driver.total_deliveries,
        acceptance_rate=float(driver.acceptance_rate),
        created_at=driver.created_at,
        updated_at=driver.updated_at,
    )


@router.get(
    "/profile",
    response_model=DriverProfileRead,
    summary="Get my driver profile",
    responses={401: {"description": "UNAUTHORIZED"}, 403: {"description": "FORBIDDEN"}},
)
def get_profile(driver: DriverProfile = Depends(get_current_driver_profile)) -> DriverProfileRead:
    return _to_profile_read(driver)


@router.put(
    "/profile",
    response_model=DriverProfileRead,
    summary="Update my driver profile",
    description="Only license_number is editable here.",
)
def update_profile(
    payload: DriverProfileUpdate,
    driver: DriverProfile = Depends(get_current_driver_profile),
    service: DriverService = Depends(get_driver_service),
) -> DriverProfileRead:
    return _to_profile_read(service.update_profile(driver, payload))


@router.post(
    "/status",
    response_model=DriverProfileRead,
    summary="Go online/offline",
    description="OFFLINE <-> AVAILABLE only; BUSY/ON_DELIVERY are set by the delivery lifecycle.",
    responses={
        400: {"description": "INVALID_DRIVER_STATUS_TRANSITION or DRIVER_HAS_ACTIVE_DELIVERY"},
        403: {"description": "DRIVER_NOT_APPROVED"},
    },
)
def set_status(
    payload: DriverStatusUpdate,
    driver: DriverProfile = Depends(get_current_driver_profile),
    service: DriverService = Depends(get_driver_service),
) -> DriverProfileRead:
    return _to_profile_read(service.set_status(driver, payload))


@router.post(
    "/status/online",
    response_model=DriverProfileRead,
    summary="Go online (spec §4)",
    description='Thin alias for POST /driver/status {"status": "AVAILABLE"}.',
    responses={
        400: {"description": "NO_ACTIVE_VEHICLE"},
        403: {"description": "DRIVER_NOT_APPROVED"},
    },
)
def go_online(
    driver: DriverProfile = Depends(get_current_driver_profile),
    service: DriverService = Depends(get_driver_service),
) -> DriverProfileRead:
    return _to_profile_read(
        service.set_status(driver, DriverStatusUpdate(status=DriverStatus.AVAILABLE))
    )


@router.post(
    "/status/offline",
    response_model=DriverProfileRead,
    summary="Go offline (spec §5)",
    description='Thin alias for POST /driver/status {"status": "OFFLINE"}.',
    responses={400: {"description": "DRIVER_HAS_ACTIVE_DELIVERY"}},
)
def go_offline(
    driver: DriverProfile = Depends(get_current_driver_profile),
    service: DriverService = Depends(get_driver_service),
) -> DriverProfileRead:
    return _to_profile_read(
        service.set_status(driver, DriverStatusUpdate(status=DriverStatus.OFFLINE))
    )


@router.post(
    "/location",
    response_model=DriverProfileRead,
    summary="Push a location update",
    description="Rejected while OFFLINE; rate-limited to 1 request per 3 seconds.",
    responses={
        400: {"description": "LOCATION_NOT_ALLOWED"},
        429: {"description": "LOCATION_RATE_LIMIT"},
    },
)
def update_location(
    payload: LocationUpdate,
    driver: DriverProfile = Depends(get_current_driver_profile),
    service: LocationService = Depends(get_location_service),
) -> DriverProfileRead:
    return _to_profile_read(service.record(driver, payload))


@router.get(
    "/dashboard",
    response_model=DriverDashboardRead,
    summary="Driver dashboard summary",
)
def get_dashboard(
    driver: DriverProfile = Depends(get_current_driver_profile),
    service: DriverService = Depends(get_driver_service),
) -> DriverDashboardRead:
    return service.get_dashboard(driver)


@router.get(
    "/earnings",
    response_model=DriverEarningsRead,
    summary="Today/weekly/monthly/total earnings",
)
def get_earnings(
    driver: DriverProfile = Depends(get_current_driver_profile),
    service: DriverEarningsService = Depends(get_earnings_service),
) -> DriverEarningsRead:
    return service.earnings(driver)
