"""Farm CRUD — every read/update/delete is ownership-checked so a farmer can
never touch another farmer's farm (IDOR protection, Phase 4 spec §22)."""

import uuid

from sqlalchemy.orm import Session

from app.core.exceptions import (
    FarmNotFoundError,
    ForbiddenError,
    InvalidAreaError,
    InvalidLocationError,
)
from app.models.address import Address
from app.models.farmer import Farm, SellerProfile
from app.repositories.farm_repository import FarmRepository
from app.repositories.product_repository import ProductRepository
from app.schemas.farm import FarmCreate, FarmUpdate, InlineAddressCreate
from app.services.region_resolver import RegionResolver


def _validate_coordinates(latitude: float | None, longitude: float | None) -> None:
    if latitude is None or longitude is None:
        return
    if not (-90 <= latitude <= 90) or not (-180 <= longitude <= 180):
        raise InvalidLocationError(
            "latitude must be between -90 and 90, longitude between -180 and 180"
        )


def _validate_area(area_hectare: float | None) -> None:
    if area_hectare is not None and area_hectare <= 0:
        raise InvalidAreaError("area_hectare must be greater than 0")


def _point(latitude: float, longitude: float) -> str:
    return f"SRID=4326;POINT({longitude} {latitude})"


class FarmService:
    def __init__(self, db: Session):
        self.db = db
        self.farms = FarmRepository(db)
        self.products = ProductRepository(db)
        self.region_resolver = RegionResolver(db)

    def _create_inline_address(
        self, farmer: SellerProfile, payload: InlineAddressCreate
    ) -> Address:
        _validate_coordinates(payload.latitude, payload.longitude)
        region = self.region_resolver.resolve(city=payload.city, district=payload.district)
        address = Address(
            user_id=farmer.user_id,
            title=payload.title,
            address_line=payload.address_line,
            city=payload.city,
            district=payload.district,
            region_id=region.id if region else None,
            latitude=payload.latitude,
            longitude=payload.longitude,
            location=_point(payload.latitude, payload.longitude),
        )
        self.db.add(address)
        self.db.flush()
        return address

    def create(self, farmer: SellerProfile, payload: FarmCreate) -> Farm:
        _validate_coordinates(payload.latitude, payload.longitude)
        _validate_area(payload.area_hectare)

        address_id = payload.address_id
        if payload.address is not None:
            address_id = self._create_inline_address(farmer, payload.address).id

        farm = Farm(
            farmer_id=farmer.id,
            name=payload.name,
            description=payload.description,
            address_id=address_id,
            area_hectare=payload.area_hectare,
            latitude=payload.latitude,
            longitude=payload.longitude,
            location=_point(payload.latitude, payload.longitude),
        )
        self.farms.create(farm)
        self.db.commit()
        return farm

    def list_for_farmer(self, farmer: SellerProfile) -> list[Farm]:
        return self.farms.list_by_farmer(farmer.id)

    def _get_owned(self, farmer: SellerProfile, farm_id: uuid.UUID) -> Farm:
        farm = self.farms.get(farm_id)
        if farm is None or not farm.is_active:
            raise FarmNotFoundError("Farm not found")
        if farm.farmer_id != farmer.id:
            raise ForbiddenError("You do not have access to this farm")
        return farm

    def get(self, farmer: SellerProfile, farm_id: uuid.UUID) -> Farm:
        return self._get_owned(farmer, farm_id)

    def update(self, farmer: SellerProfile, farm_id: uuid.UUID, payload: FarmUpdate) -> Farm:
        farm = self._get_owned(farmer, farm_id)

        _validate_coordinates(payload.latitude, payload.longitude)
        _validate_area(payload.area_hectare)

        if payload.name is not None:
            farm.name = payload.name
        if payload.description is not None:
            farm.description = payload.description
        if payload.area_hectare is not None:
            farm.area_hectare = payload.area_hectare
        if payload.latitude is not None and payload.longitude is not None:
            farm.latitude = payload.latitude
            farm.longitude = payload.longitude
            farm.location = _point(payload.latitude, payload.longitude)
        if payload.address is not None:
            farm.address_id = self._create_inline_address(farmer, payload.address).id
        elif payload.address_id is not None:
            farm.address_id = payload.address_id

        self.db.commit()
        return farm

    def delete(self, farmer: SellerProfile, farm_id: uuid.UUID) -> bool:
        """True = hard-deleted. False = soft-deleted (had products attached,
        so historical order/delivery data must stay intact — spec §23)."""
        farm = self._get_owned(farmer, farm_id)

        if self.products.count_by_farm(farm.id) > 0:
            farm.is_active = False
            self.db.commit()
            return False

        self.farms.delete(farm)
        self.db.commit()
        return True
