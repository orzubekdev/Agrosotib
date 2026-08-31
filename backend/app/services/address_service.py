"""Buyer address CRUD — ownership-checked, with the "at most one default per
user" invariant enforced transactionally (Phase 5 spec §10-11)."""

import uuid

from sqlalchemy.orm import Session

from app.core.exceptions import AddressNotFoundError, ForbiddenError, InvalidLocationError
from app.models.address import Address
from app.models.user import User
from app.repositories.address_repository import AddressRepository
from app.schemas.address import AddressCreate, AddressUpdate
from app.services.region_resolver import RegionResolver


def _validate_coordinates(latitude: float | None, longitude: float | None) -> None:
    if latitude is None or longitude is None:
        return
    if not (-90 <= latitude <= 90) or not (-180 <= longitude <= 180):
        raise InvalidLocationError(
            "latitude must be between -90 and 90, longitude between -180 and 180"
        )


def _point(latitude: float, longitude: float) -> str:
    return f"SRID=4326;POINT({longitude} {latitude})"


class AddressService:
    def __init__(self, db: Session):
        self.db = db
        self.addresses = AddressRepository(db)
        self.region_resolver = RegionResolver(db)

    def create(self, user: User, payload: AddressCreate) -> Address:
        _validate_coordinates(payload.latitude, payload.longitude)

        if payload.is_default:
            self.addresses.unset_default_for_user(user.id)

        region = self.region_resolver.resolve(city=payload.city, district=payload.district)
        address = Address(
            user_id=user.id,
            title=payload.title,
            address_line=payload.address_line,
            city=payload.city,
            district=payload.district,
            region_id=region.id if region else None,
            latitude=payload.latitude,
            longitude=payload.longitude,
            location=_point(payload.latitude, payload.longitude),
            is_default=payload.is_default,
        )
        self.addresses.create(address)
        self.db.commit()
        return address

    def list_for_user(self, user: User) -> list[Address]:
        return self.addresses.list_by_user(user.id)

    def _get_owned(self, user: User, address_id: uuid.UUID) -> Address:
        address = self.addresses.get(address_id)
        if address is None:
            raise AddressNotFoundError("Address not found")
        if address.user_id != user.id:
            raise ForbiddenError("You do not have access to this address")
        return address

    def get(self, user: User, address_id: uuid.UUID) -> Address:
        return self._get_owned(user, address_id)

    def update(self, user: User, address_id: uuid.UUID, payload: AddressUpdate) -> Address:
        address = self._get_owned(user, address_id)

        _validate_coordinates(payload.latitude, payload.longitude)

        if payload.title is not None:
            address.title = payload.title
        if payload.address_line is not None:
            address.address_line = payload.address_line
        if payload.city is not None:
            address.city = payload.city
        if payload.district is not None:
            address.district = payload.district
        if payload.latitude is not None and payload.longitude is not None:
            address.latitude = payload.latitude
            address.longitude = payload.longitude
            address.location = _point(payload.latitude, payload.longitude)
        if payload.is_default is not None:
            if payload.is_default:
                self.addresses.unset_default_for_user(user.id, exclude_id=address.id)
            address.is_default = payload.is_default

        self.db.commit()
        return address

    def delete(self, user: User, address_id: uuid.UUID) -> None:
        address = self._get_owned(user, address_id)
        self.addresses.delete(address)
        self.db.commit()
