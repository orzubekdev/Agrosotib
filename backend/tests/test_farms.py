"""Farm CRUD, ownership protection (IDOR), and location/area validation —
service-level (DB required)."""

import uuid

import pytest

from app.core.exceptions import (
    FarmNotFoundError,
    ForbiddenError,
    InvalidAreaError,
    InvalidLocationError,
)
from app.schemas.farm import FarmCreate, FarmUpdate, InlineAddressCreate
from app.services.farm_service import FarmService
from tests.factories import make_farm, make_farmer, make_product


def test_farm_create(db):
    farmer = make_farmer(db)
    service = FarmService(db)

    farm = service.create(
        farmer, FarmCreate(name="1-dala", area_hectare=12.5, latitude=41.31, longitude=69.24)
    )

    assert farm.id is not None
    assert farm.farmer_id == farmer.id
    assert farm.area_hectare == 12.5
    assert farm.is_active is True


def test_farm_create_with_inline_address(db):
    farmer = make_farmer(db)
    service = FarmService(db)

    farm = service.create(
        farmer,
        FarmCreate(
            name="1-dala",
            latitude=41.31,
            longitude=69.24,
            address=InlineAddressCreate(
                title="Asosiy xo'jalik",
                address_line="Samarqand, Payariq",
                city="Samarqand",
                district="Payariq",
                latitude=41.31,
                longitude=69.24,
            ),
        ),
    )

    assert farm.address_id is not None
    assert farm.address.city == "Samarqand"


def test_farm_list(db):
    farmer = make_farmer(db)
    make_farm(db, farmer, name="Dala 1")
    make_farm(db, farmer, name="Dala 2")

    service = FarmService(db)
    farms = service.list_for_farmer(farmer)

    assert {f.name for f in farms} == {"Dala 1", "Dala 2"}


def test_farm_retrieve(db):
    farmer = make_farmer(db)
    farm = make_farm(db, farmer)

    service = FarmService(db)
    fetched = service.get(farmer, farm.id)

    assert fetched.id == farm.id


def test_farm_update(db):
    farmer = make_farmer(db)
    farm = make_farm(db, farmer, name="Old")
    service = FarmService(db)

    updated = service.update(farmer, farm.id, FarmUpdate(name="New", area_hectare=5))

    assert updated.name == "New"
    assert updated.area_hectare == 5


def test_farm_delete_without_products_is_hard_deleted(db):
    farmer = make_farmer(db)
    farm = make_farm(db, farmer)
    service = FarmService(db)

    hard_deleted = service.delete(farmer, farm.id)

    assert hard_deleted is True
    with pytest.raises(FarmNotFoundError):
        service.get(farmer, farm.id)


def test_farm_delete_with_products_is_soft_deleted(db):
    farmer = make_farmer(db)
    farm = make_farm(db, farmer)
    make_product(db, farmer, farm_id=farm.id)
    service = FarmService(db)

    hard_deleted = service.delete(farmer, farm.id)

    assert hard_deleted is False
    # soft-deleted farms disappear from the farmer's own view too
    with pytest.raises(FarmNotFoundError):
        service.get(farmer, farm.id)


def test_farmer_ownership_protection(db):
    farmer_a = make_farmer(db)
    farmer_b = make_farmer(db)
    farm = make_farm(db, farmer_a)
    service = FarmService(db)

    with pytest.raises(ForbiddenError):
        service.get(farmer_b, farm.id)
    with pytest.raises(ForbiddenError):
        service.update(farmer_b, farm.id, FarmUpdate(name="Hijacked"))
    with pytest.raises(ForbiddenError):
        service.delete(farmer_b, farm.id)


def test_farm_not_found_for_unknown_id(db):
    farmer = make_farmer(db)
    service = FarmService(db)

    with pytest.raises(FarmNotFoundError):
        service.get(farmer, uuid.uuid4())


def test_invalid_location_rejected(db):
    farmer = make_farmer(db)
    service = FarmService(db)

    with pytest.raises(InvalidLocationError):
        service.create(farmer, FarmCreate(name="Bad", latitude=999, longitude=69.24))
    with pytest.raises(InvalidLocationError):
        service.create(farmer, FarmCreate(name="Bad", latitude=41.31, longitude=999))


def test_invalid_area_rejected(db):
    farmer = make_farmer(db)
    service = FarmService(db)

    with pytest.raises(InvalidAreaError):
        service.create(
            farmer, FarmCreate(name="Bad", latitude=41.31, longitude=69.24, area_hectare=0)
        )
    with pytest.raises(InvalidAreaError):
        service.create(
            farmer, FarmCreate(name="Bad", latitude=41.31, longitude=69.24, area_hectare=-5)
        )
