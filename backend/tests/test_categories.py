"""Product categories — service-level (DB required)."""

from app.schemas.category import ProductCategoryCreate
from app.services.category_service import CategoryService


def test_category_create_and_list(db):
    service = CategoryService(db)
    service.create(ProductCategoryCreate(name="Sabzavotlar"))
    service.create(ProductCategoryCreate(name="Mevalar"))

    categories = service.list_active()

    assert {c.name for c in categories} >= {"Sabzavotlar", "Mevalar"}


def test_category_slug_is_generated_when_not_given(db):
    service = CategoryService(db)
    category = service.create(ProductCategoryCreate(name="Sut mahsulotlari"))

    assert category.slug == "sut-mahsulotlari"


def test_inactive_categories_are_excluded_from_list(db):
    service = CategoryService(db)
    category = service.create(ProductCategoryCreate(name="Vaqtinchalik"))
    category.is_active = False
    service.db.commit()

    categories = service.list_active()

    assert category.id not in {c.id for c in categories}
