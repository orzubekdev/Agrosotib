"""Buyer address CRUD, default-address invariant, ownership protection (IDOR),
and location validation — service-level (DB required)."""

import uuid

import pytest

from app.core.exceptions import AddressNotFoundError, ForbiddenError, InvalidLocationError
from app.schemas.address import AddressCreate, AddressUpdate
from app.services.address_service import AddressService
from tests.factories import make_buyer


def test_address_create(db):
    buyer = make_buyer(db)
    service = AddressService(db)

    address = service.create(
        buyer.user,
        AddressCreate(
            address_line="Registon ko'chasi", city="Samarqand", latitude=39.65, longitude=66.97
        ),
    )

    assert address.id is not None
    assert address.user_id == buyer.user_id
    assert address.is_default is False


def test_address_list(db):
    buyer = make_buyer(db)
    service = AddressService(db)
    service.create(buyer.user, AddressCreate(address_line="A", latitude=1, longitude=1))
    service.create(buyer.user, AddressCreate(address_line="B", latitude=2, longitude=2))

    addresses = service.list_for_user(buyer.user)

    assert {a.address_line for a in addresses} == {"A", "B"}


def test_address_retrieve(db):
    buyer = make_buyer(db)
    service = AddressService(db)
    created = service.create(buyer.user, AddressCreate(address_line="A", latitude=1, longitude=1))

    fetched = service.get(buyer.user, created.id)

    assert fetched.id == created.id


def test_address_update(db):
    buyer = make_buyer(db)
    service = AddressService(db)
    created = service.create(buyer.user, AddressCreate(address_line="Old", latitude=1, longitude=1))

    updated = service.update(
        buyer.user, created.id, AddressUpdate(address_line="New", city="Toshkent")
    )

    assert updated.address_line == "New"
    assert updated.city == "Toshkent"


def test_address_delete(db):
    buyer = make_buyer(db)
    service = AddressService(db)
    created = service.create(buyer.user, AddressCreate(address_line="A", latitude=1, longitude=1))

    service.delete(buyer.user, created.id)

    with pytest.raises(AddressNotFoundError):
        service.get(buyer.user, created.id)


def test_multiple_addresses(db):
    buyer = make_buyer(db)
    service = AddressService(db)
    for i in range(3):
        service.create(buyer.user, AddressCreate(address_line=f"Addr {i}", latitude=1, longitude=1))

    assert len(service.list_for_user(buyer.user)) == 3


def test_default_address_only_one_at_a_time(db):
    buyer = make_buyer(db)
    service = AddressService(db)

    first = service.create(
        buyer.user, AddressCreate(address_line="First", latitude=1, longitude=1, is_default=True)
    )
    second = service.create(
        buyer.user, AddressCreate(address_line="Second", latitude=2, longitude=2, is_default=True)
    )

    addresses = {a.id: a for a in service.list_for_user(buyer.user)}
    assert addresses[first.id].is_default is False
    assert addresses[second.id].is_default is True


def test_default_address_can_be_switched_via_update(db):
    buyer = make_buyer(db)
    service = AddressService(db)
    first = service.create(
        buyer.user, AddressCreate(address_line="First", latitude=1, longitude=1, is_default=True)
    )
    second = service.create(
        buyer.user, AddressCreate(address_line="Second", latitude=2, longitude=2)
    )

    service.update(buyer.user, second.id, AddressUpdate(is_default=True))

    addresses = {a.id: a for a in service.list_for_user(buyer.user)}
    assert addresses[first.id].is_default is False
    assert addresses[second.id].is_default is True


def test_address_ownership_protection(db):
    buyer_a = make_buyer(db)
    buyer_b = make_buyer(db)
    service = AddressService(db)
    address = service.create(buyer_a.user, AddressCreate(address_line="A", latitude=1, longitude=1))

    with pytest.raises(ForbiddenError):
        service.get(buyer_b.user, address.id)
    with pytest.raises(ForbiddenError):
        service.update(buyer_b.user, address.id, AddressUpdate(address_line="Hijacked"))
    with pytest.raises(ForbiddenError):
        service.delete(buyer_b.user, address.id)


def test_address_not_found_for_unknown_id(db):
    buyer = make_buyer(db)
    service = AddressService(db)

    with pytest.raises(AddressNotFoundError):
        service.get(buyer.user, uuid.uuid4())


def test_invalid_location_rejected(db):
    buyer = make_buyer(db)
    service = AddressService(db)

    with pytest.raises(InvalidLocationError):
        service.create(buyer.user, AddressCreate(address_line="Bad", latitude=999, longitude=1))
    with pytest.raises(InvalidLocationError):
        service.create(buyer.user, AddressCreate(address_line="Bad", latitude=1, longitude=999))
