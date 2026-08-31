"""Public marketplace: search, filter, sort, radius search, detail, view
count, and public/private data protection — service-level (DB required)."""

from decimal import Decimal

import pytest

from app.core.exceptions import ProductNotFoundError
from app.models.enums import ProductUnit, VerificationStatus
from app.schemas.product import ProductCreate, ProductSearchFilters, ProductSort
from app.services.product_search_service import ProductSearchService
from app.services.product_service import ProductService
from tests.factories import make_address, make_category, make_farm, make_farmer

TASHKENT = (41.311081, 69.240562)
SAMARKAND = (39.627001, 66.975006)


def _active_farmer(db):
    return make_farmer(db, verification_status=VerificationStatus.APPROVED)


def _make_product(
    db, farmer, category, *, name="Pomidor", price=Decimal("8000"), farm_id=None, **kwargs
):
    payload = ProductCreate(
        name=name,
        category_id=category.id,
        farm_id=farm_id,
        price=price,
        unit=kwargs.pop("unit", ProductUnit.KG),
        available_quantity=kwargs.pop("available_quantity", 100),
        minimum_order_quantity=kwargs.pop("minimum_order_quantity", 10),
        **kwargs,
    )
    return ProductService(db).create(farmer, payload)


def test_product_search_by_text(db):
    farmer = _active_farmer(db)
    category = make_category(db)
    _make_product(db, farmer, category, name="Qizil pomidor")
    _make_product(db, farmer, category, name="Bodring")

    result = ProductSearchService(db).search(
        ProductSearchFilters(q="pomidor"), page=1, page_size=20
    )

    assert result.total == 1
    assert result.items[0].name == "Qizil pomidor"


def test_product_search_matches_category_name(db):
    farmer = _active_farmer(db)
    category = make_category(db, name="Sut mahsulotlari", slug="dairy-test")
    _make_product(db, farmer, category, name="Yogurt")

    result = ProductSearchService(db).search(
        ProductSearchFilters(q="Sut mahsulotlari"), page=1, page_size=20
    )

    assert result.total == 1


def test_product_filter_by_category_and_price(db):
    farmer = _active_farmer(db)
    veg = make_category(db, name="Veg", slug="veg-filter-test")
    fruit = make_category(db, name="Fruit", slug="fruit-filter-test")
    _make_product(db, farmer, veg, name="Cheap Veg", price=Decimal("1000"))
    _make_product(db, farmer, veg, name="Expensive Veg", price=Decimal("50000"))
    _make_product(db, farmer, fruit, name="Mid Fruit", price=Decimal("10000"))

    result = ProductSearchService(db).search(
        ProductSearchFilters(category_id=veg.id, min_price=500, max_price=5000),
        page=1,
        page_size=20,
    )

    assert result.total == 1
    assert result.items[0].name == "Cheap Veg"


def test_product_only_active_status_is_publicly_visible(db):
    farmer = make_farmer(db, verification_status=VerificationStatus.PENDING)  # forces DRAFT
    category = make_category(db)
    _make_product(db, farmer, category, name="Draft Product")

    result = ProductSearchService(db).search(ProductSearchFilters(), page=1, page_size=20)

    assert result.total == 0


def test_price_ascending_sort(db):
    farmer = _active_farmer(db)
    category = make_category(db)
    _make_product(db, farmer, category, name="B", price=Decimal("5000"))
    _make_product(db, farmer, category, name="A", price=Decimal("1000"))

    result = ProductSearchService(db).search(
        ProductSearchFilters(sort=ProductSort.PRICE_ASC), page=1, page_size=20
    )

    assert [item.name for item in result.items] == ["A", "B"]


def test_price_descending_sort(db):
    farmer = _active_farmer(db)
    category = make_category(db)
    _make_product(db, farmer, category, name="A", price=Decimal("1000"))
    _make_product(db, farmer, category, name="B", price=Decimal("5000"))

    result = ProductSearchService(db).search(
        ProductSearchFilters(sort=ProductSort.PRICE_DESC), page=1, page_size=20
    )

    assert [item.name for item in result.items] == ["B", "A"]


def test_radius_search_and_distance_sort(db):
    farmer = _active_farmer(db)
    category = make_category(db)
    tashkent_address = make_address(db, lat=TASHKENT[0], lng=TASHKENT[1])
    samarkand_address = make_address(db, lat=SAMARKAND[0], lng=SAMARKAND[1])
    tashkent_farm = make_farm(
        db, farmer, address=tashkent_address, lat=TASHKENT[0], lng=TASHKENT[1]
    )
    samarkand_farm = make_farm(
        db, farmer, address=samarkand_address, lat=SAMARKAND[0], lng=SAMARKAND[1]
    )
    _make_product(db, farmer, category, name="Near", farm_id=tashkent_farm.id)
    _make_product(db, farmer, category, name="Far", farm_id=samarkand_farm.id)

    # 50km radius around Tashkent should only catch the near product.
    within_radius = ProductSearchService(db).search(
        ProductSearchFilters(lat=TASHKENT[0], lng=TASHKENT[1], radius_km=50), page=1, page_size=20
    )
    assert {item.name for item in within_radius.items} == {"Near"}

    # Distance sort over both, no radius cutoff.
    by_distance = ProductSearchService(db).search(
        ProductSearchFilters(lat=TASHKENT[0], lng=TASHKENT[1], sort=ProductSort.DISTANCE),
        page=1,
        page_size=20,
    )
    assert [item.name for item in by_distance.items] == ["Near", "Far"]
    assert by_distance.items[0].distance_km < by_distance.items[1].distance_km


def test_product_detail_increments_view_count(db):
    farmer = _active_farmer(db)
    category = make_category(db)
    product = _make_product(db, farmer, category)
    service = ProductSearchService(db)

    detail = service.get_detail(product.slug)
    assert detail.name == product.name

    db.refresh(product)
    assert product.view_count == 1

    service.get_detail(product.slug)
    db.refresh(product)
    assert product.view_count == 2


def test_product_detail_hides_farmer_private_data(db):
    farmer = _active_farmer(db)
    category = make_category(db)
    product = _make_product(db, farmer, category)

    detail = ProductSearchService(db).get_detail(product.slug)

    dumped = detail.model_dump()
    assert "phone" not in dumped["farmer"]
    assert "user_id" not in dumped["farmer"]


def test_product_detail_not_found_for_draft(db):
    farmer = make_farmer(db, verification_status=VerificationStatus.PENDING)
    category = make_category(db)
    product = _make_product(db, farmer, category)  # forced DRAFT

    with pytest.raises(ProductNotFoundError):
        ProductSearchService(db).get_detail(product.slug)


def test_pagination(db):
    farmer = _active_farmer(db)
    category = make_category(db)
    for i in range(5):
        _make_product(db, farmer, category, name=f"Product {i}")

    page1 = ProductSearchService(db).search(ProductSearchFilters(), page=1, page_size=2)
    page2 = ProductSearchService(db).search(ProductSearchFilters(), page=2, page_size=2)

    assert len(page1.items) == 2
    assert len(page2.items) == 2
    assert page1.total == page2.total == 5
    assert page1.pages == 3
    assert {i.id for i in page1.items}.isdisjoint({i.id for i in page2.items})


def test_similar_products_same_category(db):
    farmer = _active_farmer(db)
    category = make_category(db)
    target = _make_product(db, farmer, category, name="Target", price=Decimal("8000"))
    same_category = _make_product(db, farmer, category, name="Same Category", price=Decimal("8500"))
    other_category = make_category(db, name="Other", slug="other-similar-test")
    _make_product(db, farmer, other_category, name="Unrelated", price=Decimal("99999"))

    similar = ProductSearchService(db).get_similar(target.slug)

    names = {p.name for p in similar}
    assert "Same Category" in names
    assert "Unrelated" not in names
    assert same_category.name in names
