import uuid
from datetime import UTC, datetime

from sqlalchemy import exists, func, select

from app.models.driver import Vehicle, VehicleDocument
from app.repositories.base import BaseRepository


class VehicleRepository(BaseRepository[Vehicle]):
    model = Vehicle

    def list_by_driver(self, driver_id: uuid.UUID) -> list[Vehicle]:
        return list(
            self.db.scalars(
                select(Vehicle).where(Vehicle.driver_id == driver_id).order_by(Vehicle.created_at)
            )
        )

    def get_owned(self, vehicle_id: uuid.UUID, driver_id: uuid.UUID) -> Vehicle | None:
        return self.db.scalars(
            select(Vehicle).where(Vehicle.id == vehicle_id, Vehicle.driver_id == driver_id)
        ).first()

    def plate_number_exists(
        self, plate_number: str, *, exclude_id: uuid.UUID | None = None
    ) -> bool:
        stmt = select(Vehicle.id).where(Vehicle.plate_number == plate_number)
        if exclude_id is not None:
            stmt = stmt.where(Vehicle.id != exclude_id)
        return self.db.scalar(stmt) is not None

    def has_expired_document(self, vehicle_id: uuid.UUID) -> bool:
        """Phase 8 spec §8 — a vehicle with any expired document can't be
        considered active for matching purposes, independent of its own
        `is_active` flag (which the driver controls by hand)."""
        stmt = select(
            exists().where(
                VehicleDocument.vehicle_id == vehicle_id,
                VehicleDocument.expires_at.is_not(None),
                VehicleDocument.expires_at < datetime.now(UTC),
            )
        )
        return bool(self.db.scalar(stmt))

    def count_active_by_driver(self, driver_id: uuid.UUID) -> int:
        return (
            self.db.scalar(
                select(func.count())
                .select_from(Vehicle)
                .where(Vehicle.driver_id == driver_id, Vehicle.is_active.is_(True))
            )
            or 0
        )


class VehicleDocumentRepository(BaseRepository[VehicleDocument]):
    model = VehicleDocument

    def list_by_vehicle(self, vehicle_id: uuid.UUID) -> list[VehicleDocument]:
        return list(
            self.db.scalars(
                select(VehicleDocument)
                .where(VehicleDocument.vehicle_id == vehicle_id)
                .order_by(VehicleDocument.created_at)
            )
        )

    def get_owned(self, document_id: uuid.UUID, vehicle_id: uuid.UUID) -> VehicleDocument | None:
        return self.db.scalars(
            select(VehicleDocument).where(
                VehicleDocument.id == document_id, VehicleDocument.vehicle_id == vehicle_id
            )
        ).first()
