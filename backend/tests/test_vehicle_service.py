"""Vehicle + document CRUD (Phase 8 spec §5-8, tests #2-3, #11). DB required."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from app.core.exceptions import DuplicatePlateNumberError, VehicleNotFoundError
from app.models.enums import VehicleDocumentType, VehicleType
from app.schemas.driver import VehicleCreate, VehicleDocumentCreate, VehicleUpdate
from app.services.vehicle_service import VehicleService
from tests.factories import make_driver, make_vehicle


def test_create_vehicle(db):
    driver = make_driver(db)
    vehicle = VehicleService(db).create(
        driver,
        VehicleCreate(vehicle_type=VehicleType.VAN, plate_number="01A777AA", capacity_kg=500),
    )
    assert vehicle.driver_id == driver.id
    assert vehicle.capacity_kg == Decimal("500")


def test_duplicate_plate_number_rejected(db):
    driver_a = make_driver(db)
    driver_b = make_driver(db)
    make_vehicle(db, driver_a, plate_number="01A999AA")

    with pytest.raises(DuplicatePlateNumberError):
        VehicleService(db).create(
            driver_b,
            VehicleCreate(vehicle_type=VehicleType.CAR, plate_number="01A999AA", capacity_kg=300),
        )


def test_driver_cannot_access_another_drivers_vehicle(db):
    driver_a = make_driver(db)
    driver_b = make_driver(db)
    vehicle = make_vehicle(db, driver_a)

    with pytest.raises(VehicleNotFoundError):
        VehicleService(db).get(driver_b, vehicle.id)


def test_update_vehicle(db):
    driver = make_driver(db)
    vehicle = make_vehicle(db, driver, capacity_kg=Decimal("500"))

    updated = VehicleService(db).update(
        driver, vehicle.id, VehicleUpdate(capacity_kg=800, is_active=False)
    )
    assert updated.capacity_kg == Decimal("800")
    assert updated.is_active is False


def test_delete_vehicle(db):
    driver = make_driver(db)
    vehicle = make_vehicle(db, driver)
    service = VehicleService(db)

    service.delete(driver, vehicle.id)

    with pytest.raises(VehicleNotFoundError):
        service.get(driver, vehicle.id)


def test_upload_and_list_documents(db):
    driver = make_driver(db)
    vehicle = make_vehicle(db, driver)
    service = VehicleService(db)

    service.upload_document(
        driver,
        vehicle.id,
        VehicleDocumentCreate(
            document_type=VehicleDocumentType.TECH_PASSPORT, file_url="https://x/doc.pdf"
        ),
    )

    documents = service.list_documents(driver, vehicle.id)
    assert len(documents) == 1
    assert documents[0].document_type == VehicleDocumentType.TECH_PASSPORT


def test_expired_document_flags_vehicle(db):
    from app.repositories.vehicle_repository import VehicleRepository

    driver = make_driver(db)
    vehicle = make_vehicle(db, driver)
    service = VehicleService(db)

    service.upload_document(
        driver,
        vehicle.id,
        VehicleDocumentCreate(
            document_type=VehicleDocumentType.INSURANCE,
            file_url="https://x/insurance.pdf",
            expires_at=datetime.now(UTC) - timedelta(days=1),
        ),
    )

    assert VehicleRepository(db).has_expired_document(vehicle.id) is True


def test_non_expired_document_does_not_flag_vehicle(db):
    from app.repositories.vehicle_repository import VehicleRepository

    driver = make_driver(db)
    vehicle = make_vehicle(db, driver)
    service = VehicleService(db)

    service.upload_document(
        driver,
        vehicle.id,
        VehicleDocumentCreate(
            document_type=VehicleDocumentType.INSURANCE,
            file_url="https://x/insurance.pdf",
            expires_at=datetime.now(UTC) + timedelta(days=30),
        ),
    )

    assert VehicleRepository(db).has_expired_document(vehicle.id) is False
