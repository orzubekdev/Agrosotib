"""Pydantic-only schema validation for the buyer module — no DB required."""

import pytest
from pydantic import ValidationError

from app.models.enums import BusinessType
from app.schemas.address import AddressCreate
from app.schemas.buyer import BuyerProfileUpdate


def test_company_name_is_trimmed():
    payload = BuyerProfileUpdate(company_name="  Samarqand Osh Markazi  ")
    assert payload.company_name == "Samarqand Osh Markazi"


def test_company_name_cannot_be_only_whitespace():
    with pytest.raises(ValidationError):
        BuyerProfileUpdate(company_name="   ")


def test_company_name_min_length_enforced():
    with pytest.raises(ValidationError):
        BuyerProfileUpdate(company_name="A")


def test_company_name_max_length_enforced():
    with pytest.raises(ValidationError):
        BuyerProfileUpdate(company_name="A" * 151)


def test_description_max_length_enforced():
    with pytest.raises(ValidationError):
        BuyerProfileUpdate(description="x" * 1001)


def test_tax_id_is_trimmed_and_blank_becomes_none():
    payload = BuyerProfileUpdate(tax_id="  12345  ")
    assert payload.tax_id == "12345"

    payload = BuyerProfileUpdate(tax_id="   ")
    assert payload.tax_id is None


def test_business_type_accepts_new_values():
    """HOTEL/CANTEEN were added in Phase 5 — architecture is ready for more
    (spec §5: 'yangi business type qo'shishga architecture tayyor bo'lsin')."""
    payload = BuyerProfileUpdate(business_type=BusinessType.HOTEL)
    assert payload.business_type == BusinessType.HOTEL
    payload = BuyerProfileUpdate(business_type=BusinessType.CANTEEN)
    assert payload.business_type == BusinessType.CANTEEN


def test_business_type_rejects_unknown_value():
    with pytest.raises(ValidationError):
        BuyerProfileUpdate(business_type="SPACESHIP")


def test_address_create_requires_coordinates():
    with pytest.raises(ValidationError):
        AddressCreate(address_line="Test")  # latitude/longitude missing


def test_address_create_defaults_is_default_to_false():
    address = AddressCreate(address_line="Test", latitude=41.3, longitude=69.2)
    assert address.is_default is False


def test_address_create_has_no_user_id_field():
    """IDOR guard: the owner always comes from the authenticated buyer, never
    from client input (Phase 5 spec §11)."""
    assert "user_id" not in AddressCreate.model_fields


def test_address_create_out_of_range_coordinates_pass_pydantic():
    """Range validation is done in AddressService (so it can raise
    INVALID_LOCATION), not here — mirrors app/schemas/farm.py."""
    address = AddressCreate(address_line="Test", latitude=999, longitude=999)
    assert address.latitude == 999
