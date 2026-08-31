"""Driver delivery lifecycle — current job + arrived/pickup/start/complete/
cancel (Phase 8 spec §27-32, §51)."""

import uuid
from typing import Literal

from fastapi import APIRouter, Depends, File, UploadFile
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_driver_profile
from app.models.delivery import DriverAssignment
from app.models.driver import DriverProfile
from app.schemas.base import MessageResponse
from app.schemas.delivery import (
    DeliveryCompleteRequest,
    DeliveryRequestRead,
    DriverCancelDeliveryRequest,
    DriverDeliveryRead,
    OrderSummaryForDriver,
    PointRead,
)
from app.services.delivery_service import DeliveryService

router = APIRouter(prefix="/driver/deliveries", tags=["driver-deliveries"])
current_router = APIRouter(prefix="/driver/current-delivery", tags=["driver-deliveries"])


def get_delivery_service(db: Session = Depends(get_db)) -> DeliveryService:
    return DeliveryService(db)


def _to_read(assignment: DriverAssignment) -> DriverDeliveryRead:
    delivery_request = assignment.delivery_request
    order = delivery_request.order
    pickup = order.pickup_address
    destination = order.delivery_address

    return DriverDeliveryRead(
        assignment_id=assignment.id,
        delivery_request=DeliveryRequestRead.model_validate(delivery_request),
        order=OrderSummaryForDriver(
            order_number=order.order_number,
            pickup_address_line=pickup.address_line if pickup else "",
            delivery_address_line=destination.address_line if destination else None,
            buyer_note=order.buyer_note,
        ),
        pickup=PointRead(
            latitude=float(pickup.latitude) if pickup else 0.0,
            longitude=float(pickup.longitude) if pickup else 0.0,
        ),
        destination=PointRead(
            latitude=float(destination.latitude) if destination else 0.0,
            longitude=float(destination.longitude) if destination else 0.0,
        ),
        order_status=order.status,
        assigned_at=assignment.assigned_at,
        accepted_at=assignment.accepted_at,
        started_at=assignment.started_at,
        completed_at=assignment.completed_at,
        proof_photo_url=assignment.proof_photo_url,
        proof_signature_url=assignment.proof_signature_url,
    )


@current_router.get(
    "",
    response_model=DriverDeliveryRead | None,
    summary="My active delivery, if any",
)
def get_current_delivery(
    driver: DriverProfile = Depends(get_current_driver_profile),
    service: DeliveryService = Depends(get_delivery_service),
) -> DriverDeliveryRead | None:
    assignment = service.get_current_for_driver(driver)
    return _to_read(assignment) if assignment else None


@router.post(
    "/{delivery_id}/arrived",
    response_model=DriverDeliveryRead,
    summary="Mark arrived at pickup",
    responses={
        400: {"description": "INVALID_DELIVERY_TRANSITION"},
        403: {"description": "FORBIDDEN"},
    },
)
def mark_arrived(
    delivery_id: uuid.UUID,
    driver: DriverProfile = Depends(get_current_driver_profile),
    service: DeliveryService = Depends(get_delivery_service),
) -> DriverDeliveryRead:
    return _to_read(service.mark_arrived(driver, delivery_id))


@router.post(
    "/{delivery_id}/pickup",
    response_model=DriverDeliveryRead,
    summary="Mark cargo picked up",
    responses={
        400: {"description": "INVALID_DELIVERY_TRANSITION"},
        403: {"description": "FORBIDDEN"},
    },
)
def mark_pickup(
    delivery_id: uuid.UUID,
    driver: DriverProfile = Depends(get_current_driver_profile),
    service: DeliveryService = Depends(get_delivery_service),
) -> DriverDeliveryRead:
    return _to_read(service.mark_picked_up(driver, delivery_id))


@router.post(
    "/{delivery_id}/start",
    response_model=DriverDeliveryRead,
    summary="Start transit",
    description="Generates the buyer's delivery code (sent via notification).",
    responses={
        400: {"description": "INVALID_DELIVERY_TRANSITION"},
        403: {"description": "FORBIDDEN"},
    },
)
def start_delivery(
    delivery_id: uuid.UUID,
    driver: DriverProfile = Depends(get_current_driver_profile),
    service: DeliveryService = Depends(get_delivery_service),
) -> DriverDeliveryRead:
    return _to_read(service.start_transit(driver, delivery_id))


@router.post(
    "/{delivery_id}/proof",
    response_model=DriverDeliveryRead,
    summary="Upload optional proof-of-delivery photo or signature (spec §75)",
    responses={
        400: {"description": "INVALID_IMAGE_TYPE or IMAGE_TOO_LARGE"},
        403: {"description": "FORBIDDEN"},
        404: {"description": "DELIVERY_ASSIGNMENT_NOT_FOUND"},
    },
)
async def upload_proof(
    delivery_id: uuid.UUID,
    kind: Literal["photo", "signature"],
    file: UploadFile = File(...),
    driver: DriverProfile = Depends(get_current_driver_profile),
    service: DeliveryService = Depends(get_delivery_service),
) -> DriverDeliveryRead:
    content = await file.read()
    assignment = service.upload_proof(
        driver,
        delivery_id,
        kind=kind,
        content_type=file.content_type or "",
        content=content,
    )
    return _to_read(assignment)


@router.post(
    "/{delivery_id}/complete",
    response_model=DriverDeliveryRead,
    summary="Complete delivery with the buyer's code",
    responses={
        400: {"description": "INVALID_DELIVERY_TRANSITION or INVALID_DELIVERY_CODE"},
        403: {"description": "FORBIDDEN"},
        429: {"description": "DELIVERY_CODE_ATTEMPTS_EXCEEDED"},
    },
)
def complete_delivery(
    delivery_id: uuid.UUID,
    payload: DeliveryCompleteRequest,
    driver: DriverProfile = Depends(get_current_driver_profile),
    service: DeliveryService = Depends(get_delivery_service),
) -> DriverDeliveryRead:
    return _to_read(service.complete(driver, delivery_id, delivery_code=payload.delivery_code))


@router.post(
    "/{delivery_id}/cancel",
    response_model=MessageResponse,
    summary="Cancel my assignment (reassignment starts immediately)",
    responses={
        400: {"description": "INVALID_DELIVERY_TRANSITION"},
        403: {"description": "FORBIDDEN"},
    },
)
def cancel_delivery(
    delivery_id: uuid.UUID,
    payload: DriverCancelDeliveryRequest,
    driver: DriverProfile = Depends(get_current_driver_profile),
    service: DeliveryService = Depends(get_delivery_service),
) -> MessageResponse:
    service.cancel(driver, delivery_id, payload)
    return MessageResponse(message="Assignment cancelled, searching for a new driver")
