"""Admin live dispatch control (Phase 16 spec §63, §98, §108-109) — retry/
cancel a stuck delivery, view its dispatch audit trail, and a live overview
of what's in flight. Distinct from `admin_drivers.py`'s `deliveries_router`
(`/admin/deliveries`, Phase 8/11 delivery *monitoring* + reassignment) —
this router is the dispatch-*operations* surface, gated by the narrower
`dispatch.manage` permission rather than `deliveries.reassign`.
"""

import uuid

from fastapi import APIRouter, Body, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_permission
from app.models.enums import DeliveryRequestStatus, DriverStatus
from app.models.user import User
from app.repositories.delivery_repository import DeliveryRequestRepository
from app.repositories.driver_repository import DriverProfileRepository
from app.schemas.delivery import AdminDeliveryRead, DispatchLogRead
from app.services.delivery_service import DeliveryService

router = APIRouter(prefix="/admin/dispatch", tags=["admin"])

_require_dispatch = require_permission("dispatch.manage")


def get_delivery_service(db: Session = Depends(get_db)) -> DeliveryService:
    return DeliveryService(db)


@router.get("/overview", summary="Live dispatch snapshot for the admin dashboard")
def overview(
    _admin: User = Depends(_require_dispatch),
    db: Session = Depends(get_db),
) -> dict:
    deliveries = DeliveryRequestRepository(db)
    drivers = DriverProfileRepository(db)

    return {
        "searching": deliveries.count_by_status(DeliveryRequestStatus.SEARCHING),
        "offer_sent": deliveries.count_by_status(DeliveryRequestStatus.OFFER_SENT),
        "assigned": deliveries.count_by_status(DeliveryRequestStatus.ASSIGNED),
        "in_transit": deliveries.count_by_status(DeliveryRequestStatus.IN_TRANSIT),
        "failed": deliveries.count_by_status(DeliveryRequestStatus.FAILED),
        "active_total": deliveries.count_active(),
        "drivers_available": drivers.count_by_status(DriverStatus.AVAILABLE),
        "drivers_busy": drivers.count_by_status(DriverStatus.BUSY),
    }


@router.get(
    "/{delivery_request_id}/logs",
    response_model=list[DispatchLogRead],
    summary="Dispatch audit trail for one delivery",
    responses={404: {"description": "DELIVERY_REQUEST_NOT_FOUND"}},
)
def dispatch_logs(
    delivery_request_id: uuid.UUID,
    _admin: User = Depends(_require_dispatch),
    service: DeliveryService = Depends(get_delivery_service),
) -> list[DispatchLogRead]:
    logs = service.admin_dispatch_logs(delivery_request_id)
    return [DispatchLogRead.model_validate(log) for log in logs]


@router.post(
    "/{delivery_request_id}/retry",
    response_model=AdminDeliveryRead,
    summary="Force a fresh dispatch round",
    responses={
        400: {"description": "INVALID_DELIVERY_TRANSITION"},
        404: {"description": "DELIVERY_REQUEST_NOT_FOUND"},
    },
)
def retry_dispatch(
    delivery_request_id: uuid.UUID,
    admin: User = Depends(_require_dispatch),
    service: DeliveryService = Depends(get_delivery_service),
) -> AdminDeliveryRead:
    delivery_request = service.admin_retry_dispatch(admin, delivery_request_id)
    return AdminDeliveryRead.model_validate(delivery_request)


@router.post(
    "/{delivery_request_id}/cancel",
    response_model=AdminDeliveryRead,
    summary="Force-abandon a delivery still in the dispatch pipeline",
    responses={
        400: {"description": "INVALID_DELIVERY_TRANSITION"},
        404: {"description": "DELIVERY_REQUEST_NOT_FOUND"},
    },
)
def cancel_dispatch(
    delivery_request_id: uuid.UUID,
    reason: str | None = Body(None, embed=True),
    admin: User = Depends(_require_dispatch),
    service: DeliveryService = Depends(get_delivery_service),
) -> AdminDeliveryRead:
    delivery_request = service.admin_cancel_dispatch(admin, delivery_request_id, reason=reason)
    return AdminDeliveryRead.model_validate(delivery_request)
