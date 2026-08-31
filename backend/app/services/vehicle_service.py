"""Driver vehicle + vehicle-document CRUD (Phase 8 spec §5-8). Ownership is
always derived from the authenticated driver — never from a client-supplied
`driver_id`/`vehicle_id` in the request body (IDOR guard, same pattern as
ProductService)."""

import uuid

from sqlalchemy.orm import Session

from app.core.exceptions import (
    DuplicatePlateNumberError,
    VehicleDocumentNotFoundError,
    VehicleNotFoundError,
)
from app.models.driver import DriverProfile, Vehicle, VehicleDocument
from app.repositories.vehicle_repository import VehicleDocumentRepository, VehicleRepository
from app.schemas.driver import VehicleCreate, VehicleDocumentCreate, VehicleUpdate


class VehicleService:
    def __init__(self, db: Session):
        self.db = db
        self.vehicles = VehicleRepository(db)
        self.documents = VehicleDocumentRepository(db)

    def create(self, driver: DriverProfile, payload: VehicleCreate) -> Vehicle:
        if self.vehicles.plate_number_exists(payload.plate_number):
            raise DuplicatePlateNumberError(f"Plate {payload.plate_number} is already registered")

        vehicle = Vehicle(
            driver_id=driver.id,
            vehicle_type=payload.vehicle_type,
            brand=payload.brand,
            model=payload.model,
            plate_number=payload.plate_number,
            capacity_kg=payload.capacity_kg,
            year=payload.year,
        )
        self.vehicles.create(vehicle)
        self.db.commit()
        return vehicle

    def list_for_driver(self, driver: DriverProfile) -> list[Vehicle]:
        return self.vehicles.list_by_driver(driver.id)

    def _get_owned(self, driver: DriverProfile, vehicle_id: uuid.UUID) -> Vehicle:
        vehicle = self.vehicles.get_owned(vehicle_id, driver.id)
        if vehicle is None:
            raise VehicleNotFoundError("Vehicle not found")
        return vehicle

    def get(self, driver: DriverProfile, vehicle_id: uuid.UUID) -> Vehicle:
        return self._get_owned(driver, vehicle_id)

    def update(
        self, driver: DriverProfile, vehicle_id: uuid.UUID, payload: VehicleUpdate
    ) -> Vehicle:
        vehicle = self._get_owned(driver, vehicle_id)
        if payload.brand is not None:
            vehicle.brand = payload.brand
        if payload.model is not None:
            vehicle.model = payload.model
        if payload.capacity_kg is not None:
            vehicle.capacity_kg = payload.capacity_kg
        if payload.year is not None:
            vehicle.year = payload.year
        if payload.is_active is not None:
            vehicle.is_active = payload.is_active
        self.db.commit()
        return vehicle

    def delete(self, driver: DriverProfile, vehicle_id: uuid.UUID) -> None:
        vehicle = self._get_owned(driver, vehicle_id)
        self.vehicles.delete(vehicle)
        self.db.commit()

    # -- admin --------------------------------------------------------------

    def admin_list_documents(self, vehicle_id: uuid.UUID) -> list[VehicleDocument]:
        return self.documents.list_by_vehicle(vehicle_id)

    def admin_set_active(self, vehicle_id: uuid.UUID, *, is_active: bool) -> Vehicle:
        """Phase 11 spec §15 — admin activate/deactivate a driver's vehicle,
        no ownership check (unlike the driver-facing methods above)."""
        vehicle = self.vehicles.get(vehicle_id)
        if vehicle is None:
            raise VehicleNotFoundError("Vehicle not found")
        vehicle.is_active = is_active
        self.db.commit()
        return vehicle

    # -- documents --------------------------------------------------------

    def upload_document(
        self, driver: DriverProfile, vehicle_id: uuid.UUID, payload: VehicleDocumentCreate
    ) -> VehicleDocument:
        vehicle = self._get_owned(driver, vehicle_id)
        document = VehicleDocument(
            vehicle_id=vehicle.id,
            document_type=payload.document_type,
            document_number=payload.document_number,
            file_url=payload.file_url,
            expires_at=payload.expires_at,
        )
        self.documents.create(document)
        self.db.commit()
        return document

    def list_documents(self, driver: DriverProfile, vehicle_id: uuid.UUID) -> list[VehicleDocument]:
        self._get_owned(driver, vehicle_id)
        return self.documents.list_by_vehicle(vehicle_id)

    def delete_document(
        self, driver: DriverProfile, vehicle_id: uuid.UUID, document_id: uuid.UUID
    ) -> None:
        vehicle = self._get_owned(driver, vehicle_id)
        document = self.documents.get_owned(document_id, vehicle.id)
        if document is None:
            raise VehicleDocumentNotFoundError("Document not found")
        self.documents.delete(document)
        self.db.commit()
