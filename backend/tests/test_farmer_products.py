"""Farmer product CRUD, the APPROVED+ACTIVE→ACTIVE business rule, ownership
protection, and image upload — service-level (DB required)."""

import uuid

import pytest

from app.core.exceptions import (
    ForbiddenError,
    ImageTooLargeError,
    InvalidImageTypeError,
    ProductNotFoundError,
    SellerSuspendedError,
)
from app.models.enums import FarmerStatus, ProductStatus, ProductUnit, VerificationStatus
from app.schemas.product import ProductCreate, ProductStatusUpdate, ProductUpdate
from app.services.product_image_service import ProductImageService
from app.services.product_service import ProductService
from tests.factories import make_category, make_farmer

PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 20


def _create_payload(**overrides) -> ProductCreate:
    kwargs = dict(
        name="Pomidor",
        category_id=overrides.pop("category_id"),
        price=8000,
        unit=ProductUnit.KG,
        available_quantity=100,
        minimum_order_quantity=10,
    )
    kwargs.update(overrides)
    return ProductCreate(**kwargs)


def test_farmer_creates_product(db):
    farmer = make_farmer(db, verification_status=VerificationStatus.APPROVED)
    category = make_category(db)
    service = ProductService(db)

    product = service.create(farmer, _create_payload(category_id=category.id))

    assert product.id is not None
    assert product.slug == "pomidor"
    assert product.status == ProductStatus.ACTIVE
    assert product.farmer_id == farmer.id


def test_unapproved_farmer_product_stays_draft(db):
    farmer = make_farmer(db, verification_status=VerificationStatus.PENDING)
    category = make_category(db)
    service = ProductService(db)

    product = service.create(
        farmer, _create_payload(category_id=category.id, status=ProductStatus.ACTIVE)
    )

    assert product.status == ProductStatus.DRAFT


def test_rejected_farmer_product_stays_draft(db):
    farmer = make_farmer(db, verification_status=VerificationStatus.REJECTED)
    category = make_category(db)
    service = ProductService(db)

    product = service.create(farmer, _create_payload(category_id=category.id))

    assert product.status == ProductStatus.DRAFT


def test_suspended_farmer_cannot_create_product(db):
    farmer = make_farmer(
        db, verification_status=VerificationStatus.APPROVED, status=FarmerStatus.SUSPENDED
    )
    category = make_category(db)
    service = ProductService(db)

    with pytest.raises(SellerSuspendedError):
        service.create(farmer, _create_payload(category_id=category.id))


def test_product_update(db):
    farmer = make_farmer(db, verification_status=VerificationStatus.APPROVED)
    category = make_category(db)
    service = ProductService(db)
    product = service.create(farmer, _create_payload(category_id=category.id))

    updated = service.update(farmer, product.id, ProductUpdate(price=9500, name="Yangi Pomidor"))

    assert updated.price == 9500
    assert updated.name == "Yangi Pomidor"


def test_product_quantity_update_triggers_out_of_stock(db):
    farmer = make_farmer(db, verification_status=VerificationStatus.APPROVED)
    category = make_category(db)
    service = ProductService(db)
    product = service.create(farmer, _create_payload(category_id=category.id))
    assert product.status == ProductStatus.ACTIVE

    service.update(farmer, product.id, ProductUpdate(available_quantity=0))
    assert product.status == ProductStatus.OUT_OF_STOCK

    service.update(farmer, product.id, ProductUpdate(available_quantity=50))
    assert product.status == ProductStatus.ACTIVE


def test_product_status_patch(db):
    farmer = make_farmer(db, verification_status=VerificationStatus.APPROVED)
    category = make_category(db)
    service = ProductService(db)
    product = service.create(farmer, _create_payload(category_id=category.id))

    deactivated = service.set_status(
        farmer, product.id, ProductStatusUpdate(status=ProductStatus.INACTIVE)
    )
    assert deactivated.status == ProductStatus.INACTIVE


def test_unapproved_farmer_cannot_activate_via_status_patch(db):
    farmer = make_farmer(db, verification_status=VerificationStatus.PENDING)
    category = make_category(db)
    service = ProductService(db)
    product = service.create(farmer, _create_payload(category_id=category.id))
    assert product.status == ProductStatus.DRAFT

    result = service.set_status(
        farmer, product.id, ProductStatusUpdate(status=ProductStatus.ACTIVE)
    )
    assert result.status == ProductStatus.DRAFT


def test_product_ownership_protection(db):
    farmer_a = make_farmer(db, verification_status=VerificationStatus.APPROVED)
    farmer_b = make_farmer(db, verification_status=VerificationStatus.APPROVED)
    category = make_category(db)
    service = ProductService(db)
    product = service.create(farmer_a, _create_payload(category_id=category.id))

    with pytest.raises(ForbiddenError):
        service.get(farmer_b, product.id)
    with pytest.raises(ForbiddenError):
        service.update(farmer_b, product.id, ProductUpdate(name="Hijacked"))
    with pytest.raises(ForbiddenError):
        service.delete(farmer_b, product.id)


def test_product_not_found(db):
    farmer = make_farmer(db)
    service = ProductService(db)

    with pytest.raises(ProductNotFoundError):
        service.get(farmer, uuid.uuid4())


def test_product_hard_delete_without_order_history(db):
    farmer = make_farmer(db, verification_status=VerificationStatus.APPROVED)
    category = make_category(db)
    service = ProductService(db)
    product = service.create(farmer, _create_payload(category_id=category.id))

    hard_deleted = service.delete(farmer, product.id)

    assert hard_deleted is True
    with pytest.raises(ProductNotFoundError):
        service.get(farmer, product.id)


def test_product_image_upload(db):
    farmer = make_farmer(db, verification_status=VerificationStatus.APPROVED)
    category = make_category(db)
    product_service = ProductService(db)
    image_service = ProductImageService(db)
    product = product_service.create(farmer, _create_payload(category_id=category.id))

    image = image_service.upload(product, content_type="image/png", content=PNG_BYTES)

    assert image.product_id == product.id
    assert image.sort_order == 0


def test_product_image_rejects_invalid_type(db):
    farmer = make_farmer(db, verification_status=VerificationStatus.APPROVED)
    category = make_category(db)
    product_service = ProductService(db)
    image_service = ProductImageService(db)
    product = product_service.create(farmer, _create_payload(category_id=category.id))

    with pytest.raises(InvalidImageTypeError):
        image_service.upload(product, content_type="application/pdf", content=b"not an image")


def test_product_image_rejects_oversized_file(db):
    farmer = make_farmer(db, verification_status=VerificationStatus.APPROVED)
    category = make_category(db)
    product_service = ProductService(db)
    image_service = ProductImageService(db)
    product = product_service.create(farmer, _create_payload(category_id=category.id))
    oversized_content = PNG_BYTES + b"\x00" * image_service.settings.max_image_size_bytes

    with pytest.raises(ImageTooLargeError):
        image_service.upload(product, content_type="image/png", content=oversized_content)
