"""Category CRUD with cycle-detection + product moderation (Phase 11 spec
§16-18, tests #8). DB required."""

import pytest

from app.core.exceptions import CategoryInUseError, InvalidCategoryParentError, ProductNotFoundError
from app.models.enums import ProductModerationStatus, ProductRejectionReason
from app.schemas.category import ProductCategoryCreate, ProductCategoryUpdate
from app.schemas.product import ProductModerationUpdate
from app.services.category_service import CategoryService
from app.services.product_search_service import ProductSearchService
from app.services.product_service import ProductService
from tests.factories import make_category, make_farmer, make_product


def test_create_category_with_parent(db):
    service = CategoryService(db)
    parent = service.create(ProductCategoryCreate(name="Sabzavotlar"))
    child = service.create(ProductCategoryCreate(name="Pomidor turlari", parent_id=parent.id))
    assert child.parent_id == parent.id


def test_cannot_reparent_a_category_to_its_own_descendant(db):
    service = CategoryService(db)
    parent = service.create(ProductCategoryCreate(name="A"))
    child = service.create(ProductCategoryCreate(name="B", parent_id=parent.id))
    with pytest.raises(InvalidCategoryParentError):
        service.update(parent.id, ProductCategoryUpdate(parent_id=child.id))


def test_cannot_delete_category_with_products(db):
    category = make_category(db)
    farmer = make_farmer(db)
    make_product(db, farmer, category=category)
    db.commit()
    with pytest.raises(CategoryInUseError):
        CategoryService(db).delete(category.id)


def test_delete_empty_category_succeeds(db):
    category = make_category(db)
    db.commit()
    CategoryService(db).delete(category.id)
    assert CategoryService(db).categories.get(category.id) is None


def test_admin_moderate_rejects_a_product_and_hides_it(db):
    farmer = make_farmer(db)
    product = make_product(db, farmer)
    db.commit()
    service = ProductService(db)
    moderated = service.admin_moderate(
        product.id,
        ProductModerationUpdate(
            status=ProductModerationStatus.REJECTED,
            rejection_reason=ProductRejectionReason.BAD_PHOTO,
        ),
    )
    assert moderated.moderation_status == ProductModerationStatus.REJECTED
    assert moderated.rejection_reason == ProductRejectionReason.BAD_PHOTO

    with pytest.raises(ProductNotFoundError):
        ProductSearchService(db).get_detail(product.slug)


def test_admin_moderate_approve_clears_rejection_reason(db):
    farmer = make_farmer(db)
    product = make_product(db, farmer)
    db.commit()
    service = ProductService(db)
    service.admin_moderate(
        product.id,
        ProductModerationUpdate(
            status=ProductModerationStatus.REJECTED,
            rejection_reason=ProductRejectionReason.DUPLICATE,
        ),
    )
    approved = service.admin_moderate(
        product.id, ProductModerationUpdate(status=ProductModerationStatus.APPROVED)
    )
    assert approved.rejection_reason is None
