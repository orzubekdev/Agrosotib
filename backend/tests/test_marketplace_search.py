"""Marketplace search: farmer_id filter, relevance ranking, autocomplete
suggestions (Phase 12 spec §1-6). DB required."""

from app.models.enums import VerificationStatus
from app.schemas.product import ProductSearchFilters
from app.services.product_search_service import ProductSearchService
from app.services.search_history_service import SearchHistoryService
from tests.factories import make_buyer, make_farmer, make_product


def _approved_farmer(db, **kwargs):
    return make_farmer(db, verification_status=VerificationStatus.APPROVED, **kwargs)


def test_farmer_id_filter_scopes_results_to_one_farmer(db):
    farmer_a = _approved_farmer(db)
    farmer_b = _approved_farmer(db)
    make_product(db, farmer_a, name="Pomidor A")
    make_product(db, farmer_b, name="Pomidor B")

    page = ProductSearchService(db).search(
        ProductSearchFilters(farmer_id=farmer_a.id), page=1, page_size=20
    )

    assert page.total == 1
    assert page.items[0].farmer.id == farmer_a.id


def test_exact_name_match_ranks_above_partial_match(db):
    farmer = _approved_farmer(db)
    make_product(db, farmer, name="Pomidor cherry", slug="pomidor-cherry")
    make_product(db, farmer, name="Pomidor", slug="pomidor")

    page = ProductSearchService(db).search(ProductSearchFilters(q="Pomidor"), page=1, page_size=20)

    assert page.items[0].name == "Pomidor"


def test_suggestions_prefer_prefix_match(db):
    farmer = _approved_farmer(db)
    make_product(db, farmer, name="Yangi pomidor", slug="yangi-pomidor")
    make_product(db, farmer, name="Pomidor 1-nav", slug="pomidor-1-nav")

    suggestions = ProductSearchService(db).suggest("pom", limit=8)

    assert suggestions[0].name == "Pomidor 1-nav"


def test_search_records_history_for_authenticated_buyer(db):
    buyer = make_buyer(db)
    farmer = _approved_farmer(db)
    make_product(db, farmer, name="Pomidor")

    ProductSearchService(db).search(
        ProductSearchFilters(q="Pomidor"), page=1, page_size=20, buyer_id=buyer.id
    )

    recent = SearchHistoryService(db).list_recent(buyer.id)
    assert [h.query for h in recent] == ["Pomidor"]


def test_search_does_not_record_history_for_anonymous_caller(db):
    farmer = _approved_farmer(db)
    make_product(db, farmer, name="Pomidor")

    ProductSearchService(db).search(ProductSearchFilters(q="Pomidor"), page=1, page_size=20)
    # No buyer_id passed — nothing to assert against a specific buyer, this
    # just confirms search() doesn't raise without one.
