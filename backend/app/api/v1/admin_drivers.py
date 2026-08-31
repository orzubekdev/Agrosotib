"""Admin driver management + delivery monitoring (Phase 8 spec §54-55,
Phase 11 spec §13-15, §24)."""

import uuid
from datetime import date, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_permission
from app.models.driver import DriverProfile
from app.models.enums import (
    DeliveryRequestStatus,
    DriverAdminStatus,
    DriverStatus,
    VehicleType,
    VerificationStatus,
)
from app.models.user import User
from app.schemas.delivery import AdminDeliveryRead
from app.schemas.driver import (
    AdminDriverRead,
    DriverAdminStatusUpdate,
    DriverEarningsRead,
    DriverListFilters,
    DriverSuspensionUpdate,
    DriverVerificationUpdate,
    VehicleDocumentRead,
    VehicleRead,
)
from app.schemas.driver_performance import DriverPerformanceRead
from app.schemas.pagination import Page
from app.services.delivery_service import DeliveryService
from app.services.driver_performance_service import DriverPerformanceService
from app.services.driver_service import DriverService
from app.services.vehicle_service import VehicleService

router = APIRouter(prefix="/admin/drivers", tags=["admin"])
deliveries_router = APIRouter(prefix="/admin/deliveries", tags=["admin"])

_require_read = require_permission("drivers.read")
_require_verify = require_permission("drivers.verify")
_require_suspend = require_permission("drivers.suspend")
_require_vehicles_read = require_permission("vehicles.read")
_require_vehicles_manage = require_permission("vehicles.manage")
_require_deliveries_read = require_permission("deliveries.read")
_require_reassign = require_permission("deliveries.reassign")


def get_driver_service(db: Session = Depends(get_db)) -> DriverService:
    return DriverService(db)


def get_delivery_service(db: Session = Depends(get_db)) -> DeliveryService:
    return DeliveryService(db)


def get_vehicle_service(db: Session = Depends(get_db)) -> VehicleService:
    return VehicleService(db)


def get_driver_performance_service(db: Session = Depends(get_db)) -> DriverPerformanceService:
    return DriverPerformanceService(db)


def _to_admin_read(driver: DriverProfile, vehicles_count: int) -> AdminDriverRead:
    return AdminDriverRead(
        id=driver.id,
        user_id=driver.user_id,
        full_name=driver.user.full_name,
        phone=driver.user.phone,
        license_number=driver.license_number,
        verification_status=driver.verification_status,
        status=driver.status,
        admin_status=driver.admin_status,
        rating=float(driver.rating),
        total_deliveries=driver.total_deliveries,
        acceptance_rate=float(driver.acceptance_rate),
        vehicles_count=vehicles_count,
        created_at=driver.created_at,
        updated_at=driver.updated_at,
    )


@router.get("", response_model=Page[AdminDriverRead], summary="List drivers")
def list_drivers(
    status: DriverStatus | None = None,
    admin_status: DriverAdminStatus | None = None,
    verification_status: VerificationStatus | None = None,
    min_rating: float | None = Query(None, ge=0, le=5),
    vehicle_type: VehicleType | None = None,
    created_after: date | None = None,
    created_before: date | None = None,
    search: str | None = Query(None, max_length=255),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    _admin: User = Depends(_require_read),
    service: DriverService = Depends(get_driver_service),
) -> Page[AdminDriverRead]:
    filters = DriverListFilters(
        status=status,
        admin_status=admin_status,
        verification_status=verification_status,
        min_rating=min_rating,
        vehicle_type=vehicle_type,
        created_after=created_after,
        created_before=created_before,
        search=search,
    )
    items, vehicle_counts, total = service.admin_list(filters, page=page, page_size=page_size)
    return Page.of(
        [_to_admin_read(d, vehicle_counts.get(d.id, 0)) for d in items],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.get(
    "/{driver_id}",
    response_model=AdminDriverRead,
    summary="Driver details",
    responses={404: {"description": "DRIVER_NOT_FOUND"}},
)
def get_driver(
    driver_id: uuid.UUID,
    _admin: User = Depends(_require_read),
    service: DriverService = Depends(get_driver_service),
) -> AdminDriverRead:
    driver = service.admin_get(driver_id)
    return _to_admin_read(driver, service.vehicles_count(driver.id))


@router.patch(
    "/{driver_id}/verification",
    response_model=AdminDriverRead,
    summary="Approve or reject a driver",
    responses={404: {"description": "DRIVER_NOT_FOUND"}},
)
def set_verification(
    driver_id: uuid.UUID,
    payload: DriverVerificationUpdate,
    admin: User = Depends(_require_verify),
    service: DriverService = Depends(get_driver_service),
) -> AdminDriverRead:
    driver = service.admin_set_verification(admin, driver_id, payload)
    return _to_admin_read(driver, service.vehicles_count(driver.id))


@router.patch(
    "/{driver_id}/status",
    response_model=AdminDriverRead,
    summary="Force a driver's status (e.g. OFFLINE after a complaint)",
    responses={404: {"description": "DRIVER_NOT_FOUND"}},
)
def set_status(
    driver_id: uuid.UUID,
    payload: DriverAdminStatusUpdate,
    admin: User = Depends(_require_suspend),
    service: DriverService = Depends(get_driver_service),
) -> AdminDriverRead:
    driver = service.admin_set_status(admin, driver_id, payload)
    return _to_admin_read(driver, service.vehicles_count(driver.id))


@router.patch(
    "/{driver_id}/suspend",
    response_model=AdminDriverRead,
    summary="Suspend or unsuspend a driver (Phase 11 spec §14)",
    responses={404: {"description": "DRIVER_NOT_FOUND"}},
)
def set_suspension(
    driver_id: uuid.UUID,
    payload: DriverSuspensionUpdate,
    admin: User = Depends(_require_suspend),
    service: DriverService = Depends(get_driver_service),
) -> AdminDriverRead:
    driver = service.admin_set_suspension(admin, driver_id, payload)
    return _to_admin_read(driver, service.vehicles_count(driver.id))


@router.get(
    "/{driver_id}/deliveries",
    response_model=Page[AdminDeliveryRead],
    summary="A driver's assignment history",
)
def get_driver_deliveries(
    driver_id: uuid.UUID,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    _admin: User = Depends(_require_read),
    delivery_service: DeliveryService = Depends(get_delivery_service),
) -> Page[AdminDeliveryRead]:
    items, total = delivery_service.admin_list_driver_deliveries(
        driver_id, page=page, page_size=page_size
    )
    reads = [
        AdminDeliveryRead.model_validate(a.delivery_request) for a in items if a.delivery_request
    ]
    return Page.of(reads, page=page, page_size=page_size, total=total)


@router.get(
    "/{driver_id}/earnings",
    response_model=DriverEarningsRead,
    summary="A driver's earnings summary",
    responses={404: {"description": "DRIVER_NOT_FOUND"}},
)
def get_driver_earnings(
    driver_id: uuid.UUID,
    _admin: User = Depends(_require_read),
    service: DriverService = Depends(get_driver_service),
) -> DriverEarningsRead:
    return service.admin_earnings(driver_id)


@router.get(
    "/{driver_id}/performance",
    response_model=DriverPerformanceRead,
    summary="One driver's performance over a date range (Phase 13 spec §52, §71)",
    description=(
        "Distinct from GET /admin/analytics/drivers, which is platform-wide across every driver."
    ),
    responses={404: {"description": "DRIVER_NOT_FOUND"}},
)
def get_driver_performance(
    driver_id: uuid.UUID,
    date_from: date | None = None,
    date_to: date | None = None,
    _admin: User = Depends(_require_read),
    service: DriverPerformanceService = Depends(get_driver_performance_service),
) -> DriverPerformanceRead:
    today = date.today()
    return service.get(driver_id, date_from or (today - timedelta(days=30)), date_to or today)


@router.get(
    "/vehicles/{vehicle_id}/documents",
    response_model=list[VehicleDocumentRead],
    summary="View a vehicle's documents (Phase 11 spec §15)",
)
def get_vehicle_documents(
    vehicle_id: uuid.UUID,
    _admin: User = Depends(_require_vehicles_read),
    service: VehicleService = Depends(get_vehicle_service),
) -> list[VehicleDocumentRead]:
    return service.admin_list_documents(vehicle_id)


@router.patch(
    "/vehicles/{vehicle_id}/activate",
    response_model=VehicleRead,
    summary="Activate a driver's vehicle",
    responses={404: {"description": "VEHICLE_NOT_FOUND"}},
)
def activate_vehicle(
    vehicle_id: uuid.UUID,
    _admin: User = Depends(_require_vehicles_manage),
    service: VehicleService = Depends(get_vehicle_service),
) -> VehicleRead:
    return service.admin_set_active(vehicle_id, is_active=True)


@router.patch(
    "/vehicles/{vehicle_id}/deactivate",
    response_model=VehicleRead,
    summary="Deactivate a driver's vehicle",
    responses={404: {"description": "VEHICLE_NOT_FOUND"}},
)
def deactivate_vehicle(
    vehicle_id: uuid.UUID,
    _admin: User = Depends(_require_vehicles_manage),
    service: VehicleService = Depends(get_vehicle_service),
) -> VehicleRead:
    return service.admin_set_active(vehicle_id, is_active=False)


@deliveries_router.get(
    "", response_model=Page[AdminDeliveryRead], summary="Monitor active deliveries"
)
def list_deliveries(
    status: DeliveryRequestStatus | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    _admin: User = Depends(_require_deliveries_read),
    service: DeliveryService = Depends(get_delivery_service),
) -> Page[AdminDeliveryRead]:
    items, total = service.admin_list_deliveries(status=status, page=page, page_size=page_size)
    return Page.of(
        [AdminDeliveryRead.model_validate(d) for d in items],
        page=page,
        page_size=page_size,
        total=total,
    )


@deliveries_router.get(
    "/{delivery_request_id}/candidate-drivers",
    summary="Eligible drivers to reassign this delivery to (Phase 11 spec §24)",
    responses={404: {"description": "DELIVERY_REQUEST_NOT_FOUND"}},
)
def candidate_drivers(
    delivery_request_id: uuid.UUID,
    _admin: User = Depends(_require_reassign),
    service: DeliveryService = Depends(get_delivery_service),
) -> list[dict]:
    candidates = service.admin_candidate_drivers(delivery_request_id)
    return [
        {
            "driver_id": str(driver.id),
            "full_name": driver.user.full_name,
            "phone": driver.user.phone,
            "rating": float(driver.rating),
            "distance_km": round(distance, 2),
        }
        for driver, distance in candidates
    ]


@deliveries_router.post(
    "/{delivery_request_id}/reassign",
    response_model=AdminDeliveryRead,
    summary="Reassign a delivery to a different driver (Phase 11 spec §24)",
    responses={
        400: {"description": "DRIVER_REASSIGNMENT_NOT_POSSIBLE"},
        404: {"description": "DELIVERY_REQUEST_NOT_FOUND or DRIVER_NOT_FOUND"},
    },
)
def reassign_driver(
    delivery_request_id: uuid.UUID,
    new_driver_id: uuid.UUID,
    reason: str | None = None,
    admin: User = Depends(_require_reassign),
    service: DeliveryService = Depends(get_delivery_service),
) -> AdminDeliveryRead:
    assignment = service.admin_reassign(admin, delivery_request_id, new_driver_id, reason=reason)
    return AdminDeliveryRead.model_validate(assignment.delivery_request)
