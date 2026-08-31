"""Driver vehicle + vehicle-document CRUD (Phase 8 spec §5-8). Ownership is
always the authenticated driver — 403/404 on anyone else's vehicle."""

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_driver_profile
from app.models.driver import DriverProfile
from app.schemas.base import MessageResponse
from app.schemas.driver import (
    VehicleCreate,
    VehicleDocumentCreate,
    VehicleDocumentRead,
    VehicleRead,
    VehicleUpdate,
)
from app.services.vehicle_service import VehicleService

router = APIRouter(prefix="/driver/vehicles", tags=["driver-vehicles"])


def get_vehicle_service(db: Session = Depends(get_db)) -> VehicleService:
    return VehicleService(db)


@router.post(
    "",
    response_model=VehicleRead,
    status_code=201,
    summary="Register a vehicle",
    responses={409: {"description": "DUPLICATE_PLATE_NUMBER"}},
)
def create_vehicle(
    payload: VehicleCreate,
    driver: DriverProfile = Depends(get_current_driver_profile),
    service: VehicleService = Depends(get_vehicle_service),
) -> VehicleRead:
    return service.create(driver, payload)


@router.get("", response_model=list[VehicleRead], summary="List my vehicles")
def list_vehicles(
    driver: DriverProfile = Depends(get_current_driver_profile),
    service: VehicleService = Depends(get_vehicle_service),
) -> list[VehicleRead]:
    return service.list_for_driver(driver)


@router.get(
    "/{vehicle_id}",
    response_model=VehicleRead,
    summary="Get one of my vehicles",
    responses={404: {"description": "VEHICLE_NOT_FOUND"}},
)
def get_vehicle(
    vehicle_id: uuid.UUID,
    driver: DriverProfile = Depends(get_current_driver_profile),
    service: VehicleService = Depends(get_vehicle_service),
) -> VehicleRead:
    return service.get(driver, vehicle_id)


@router.put(
    "/{vehicle_id}",
    response_model=VehicleRead,
    summary="Update one of my vehicles",
    responses={404: {"description": "VEHICLE_NOT_FOUND"}},
)
def update_vehicle(
    vehicle_id: uuid.UUID,
    payload: VehicleUpdate,
    driver: DriverProfile = Depends(get_current_driver_profile),
    service: VehicleService = Depends(get_vehicle_service),
) -> VehicleRead:
    return service.update(driver, vehicle_id, payload)


@router.delete(
    "/{vehicle_id}",
    response_model=MessageResponse,
    summary="Remove a vehicle",
    responses={404: {"description": "VEHICLE_NOT_FOUND"}},
)
def delete_vehicle(
    vehicle_id: uuid.UUID,
    driver: DriverProfile = Depends(get_current_driver_profile),
    service: VehicleService = Depends(get_vehicle_service),
) -> MessageResponse:
    service.delete(driver, vehicle_id)
    return MessageResponse(message="Vehicle deleted")


@router.post(
    "/{vehicle_id}/documents",
    response_model=VehicleDocumentRead,
    status_code=201,
    summary="Upload a vehicle document",
    responses={404: {"description": "VEHICLE_NOT_FOUND"}},
)
def upload_document(
    vehicle_id: uuid.UUID,
    payload: VehicleDocumentCreate,
    driver: DriverProfile = Depends(get_current_driver_profile),
    service: VehicleService = Depends(get_vehicle_service),
) -> VehicleDocumentRead:
    return service.upload_document(driver, vehicle_id, payload)


@router.get(
    "/{vehicle_id}/documents",
    response_model=list[VehicleDocumentRead],
    summary="List a vehicle's documents",
    responses={404: {"description": "VEHICLE_NOT_FOUND"}},
)
def list_documents(
    vehicle_id: uuid.UUID,
    driver: DriverProfile = Depends(get_current_driver_profile),
    service: VehicleService = Depends(get_vehicle_service),
) -> list[VehicleDocumentRead]:
    return service.list_documents(driver, vehicle_id)


@router.delete(
    "/{vehicle_id}/documents/{document_id}",
    response_model=MessageResponse,
    summary="Remove a vehicle document",
    responses={404: {"description": "VEHICLE_NOT_FOUND or VEHICLE_DOCUMENT_NOT_FOUND"}},
)
def delete_document(
    vehicle_id: uuid.UUID,
    document_id: uuid.UUID,
    driver: DriverProfile = Depends(get_current_driver_profile),
    service: VehicleService = Depends(get_vehicle_service),
) -> MessageResponse:
    service.delete_document(driver, vehicle_id, document_id)
    return MessageResponse(message="Document deleted")
