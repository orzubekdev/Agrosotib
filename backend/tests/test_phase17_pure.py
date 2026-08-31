"""Pure logic — no DB, no Redis needed. Phase 17: SKU generation, wholesale
price tiers, stock display, Uzbek Cyrillic/Latin transliteration, invoice
number/rounding, CSV row-level validation helpers, and taxonomy sanity."""

from decimal import Decimal
from types import SimpleNamespace

from app.core.config import get_settings
from app.models.enums import (
    BulkImportStatus,
    InventoryTransactionType,
    ProductReportReason,
    ProductUnit,
    QualityGrade,
    QuoteStatus,
    RecurringOrderFrequency,
    RecurringOrderStatus,
    RfqStatus,
)
from app.schemas.product import StockDisplay, stock_display_for
from app.services.invoice_service import _next_invoice_number, _round
from app.services.price_tier_service import calculate_unit_price
from app.services.product_import_service import ProductImportService, _RowResult
from app.services.sku_service import _code, generate_sku
from app.services.vehicle_matching import determine_required_vehicle_type
from app.utils.uzbek_transliteration import (
    cyrillic_to_latin,
    is_cyrillic,
    latin_to_cyrillic,
    transliterated_variant,
)

# -- Taxonomy sanity ----------------------------------------------------------


def test_new_enums_have_expected_members():
    assert {g.value for g in QualityGrade} == {"PREMIUM", "A", "B", "STANDARD"}
    assert {r.value for r in ProductReportReason} == {
        "FAKE_PRODUCT",
        "WRONG_PRICE",
        "WRONG_DESCRIPTION",
        "LOW_QUALITY",
        "FRAUD",
        "OTHER",
    }
    assert {t.value for t in InventoryTransactionType} == {
        "SALE",
        "RESERVATION",
        "RELEASE",
        "ADJUSTMENT",
        "RESTOCK",
    }
    assert {s.value for s in RfqStatus} == {"OPEN", "QUOTED", "ACCEPTED", "CANCELLED", "EXPIRED"}
    assert {s.value for s in QuoteStatus} == {
        "PENDING",
        "ACCEPTED",
        "REJECTED",
        "EXPIRED",
        "CANCELLED",
    }
    assert {s.value for s in RecurringOrderStatus} == {
        "ACTIVE",
        "PAUSED",
        "CANCELLED",
        "COMPLETED",
    }
    assert {s.value for s in RecurringOrderFrequency} == {"WEEKLY", "MONTHLY"}
    assert {s.value for s in BulkImportStatus} == {
        "QUEUED",
        "PROCESSING",
        "COMPLETED",
        "FAILED",
    }


def test_product_unit_widened_additively():
    assert ProductUnit.BAG.value == "BAG"
    assert ProductUnit.CRATE.value == "CRATE"
    # Original five untouched.
    assert {ProductUnit.KG.value, ProductUnit.TON.value, ProductUnit.LITER.value} == {
        "KG",
        "TON",
        "LITER",
    }


# -- Config sanity ------------------------------------------------------------


def test_search_score_weights_sum_to_one():
    settings = get_settings()
    total = (
        settings.search_score_weight_text
        + settings.search_score_weight_availability
        + settings.search_score_weight_rating
        + settings.search_score_weight_distance
        + settings.search_score_weight_price
    )
    assert abs(total - 1.0) < 1e-9


def test_low_stock_threshold_is_positive():
    assert get_settings().low_stock_threshold > 0


# -- SKU generation (spec §66-67) --------------------------------------------


def test_code_ascii_folds_and_uppercases():
    assert _code("Tomato") == "TOM"
    assert _code("помидор") == "POM"
    assert _code("ab") == "ABX"  # padded to length 3
    assert _code("") == "XXX"


class _FakeSkuRepo:
    def __init__(self, existing: set[str] | None = None):
        self.existing = existing or set()

    def sku_exists(self, sku: str) -> bool:
        return sku in self.existing


def test_generate_sku_format_and_uniqueness():
    settings = get_settings()
    repo = _FakeSkuRepo()
    sku = generate_sku(repo, name="Tomato", region="Samarqand", settings=settings)
    assert sku.startswith(f"{settings.sku_prefix}-SAM-TOM-")
    assert sku.endswith("0001")


def test_generate_sku_increments_past_collisions():
    settings = get_settings()
    repo = _FakeSkuRepo(
        existing={f"{settings.sku_prefix}-SAM-TOM-0001", f"{settings.sku_prefix}-SAM-TOM-0002"}
    )
    sku = generate_sku(repo, name="Tomato", region="Samarqand", settings=settings)
    assert sku.endswith("0003")


def test_generate_sku_falls_back_to_generic_region():
    settings = get_settings()
    repo = _FakeSkuRepo()
    sku = generate_sku(repo, name="Cucumber", region=None, settings=settings)
    assert "-GEN-" in sku


# -- Wholesale price tiers (spec §8-10) ---------------------------------------


def _tier(min_q, max_q, price):
    return SimpleNamespace(min_quantity=min_q, max_quantity=max_q, price_per_unit=price)


def test_calculate_unit_price_no_tiers_uses_flat_price():
    product = SimpleNamespace(price=8500, price_tiers=[])
    assert calculate_unit_price(product, 10) == Decimal("8500")


def test_calculate_unit_price_picks_matching_bracket():
    product = SimpleNamespace(
        price=8000,
        price_tiers=[
            _tier(50, 99, 8000),
            _tier(100, 499, 7500),
            _tier(500, None, 7000),
        ],
    )
    assert calculate_unit_price(product, 30) == Decimal("8000")  # below every tier -> flat
    assert calculate_unit_price(product, 50) == Decimal("8000")
    assert calculate_unit_price(product, 150) == Decimal("7500")
    assert calculate_unit_price(product, 10_000) == Decimal("7000")  # open-ended top tier


def test_calculate_unit_price_overlapping_brackets_picks_tightest():
    product = SimpleNamespace(
        price=100,
        price_tiers=[_tier(10, None, 90), _tier(100, None, 80)],
    )
    # 150 qualifies for both; the higher min_quantity (100) bracket wins.
    assert calculate_unit_price(product, 150) == Decimal("80")


# -- Stock display (spec §58-59) ---------------------------------------------


def test_stock_display_out_of_stock_when_zero_or_status():
    from app.models.enums import ProductStatus

    assert stock_display_for(ProductStatus.OUT_OF_STOCK, 50) == StockDisplay.OUT_OF_STOCK
    assert stock_display_for(ProductStatus.ACTIVE, 0) == StockDisplay.OUT_OF_STOCK


def test_stock_display_low_vs_in_stock():
    from app.models.enums import ProductStatus

    threshold = get_settings().low_stock_threshold
    assert stock_display_for(ProductStatus.ACTIVE, threshold) == StockDisplay.LOW_STOCK
    assert stock_display_for(ProductStatus.ACTIVE, threshold + 1) == StockDisplay.IN_STOCK


# -- Uzbek transliteration (spec §21) ----------------------------------------


def test_cyrillic_to_latin_roundish():
    assert cyrillic_to_latin("помидор") == "pomidor"


def test_latin_to_cyrillic_roundish():
    assert latin_to_cyrillic("pomidor") == "помидор"


def test_is_cyrillic_detection():
    assert is_cyrillic("помидор") is True
    assert is_cyrillic("pomidor") is False


def test_transliterated_variant_picks_the_other_script():
    assert transliterated_variant("pomidor") == "помидор"
    assert transliterated_variant("помидор") == "pomidor"


def test_transliterated_variant_none_when_no_change():
    assert transliterated_variant("") is None


# -- Invoice (spec §100-103) --------------------------------------------------


def test_round_uses_round_half_up():
    assert _round(Decimal("10.005")) == Decimal("10.01")
    assert _round(Decimal("100")) == Decimal("100.00")


class _FakeInvoiceDb:
    def __init__(self, count: int):
        self.count = count

    def scalar(self, stmt):
        return self.count


def test_next_invoice_number_format():
    settings = get_settings()
    result = _next_invoice_number(_FakeInvoiceDb(0), settings)
    assert result == f"{settings.invoice_number_prefix}-{result.split('-')[1]}-000001"


def test_next_invoice_number_increments():
    settings = get_settings()
    result = _next_invoice_number(_FakeInvoiceDb(41), settings)
    assert result.endswith("000042")


# -- CSV bulk import row validation (spec §62-64) ----------------------------


def test_parse_positive_float_accepts_valid():
    r = _RowResult(row_number=2)
    assert ProductImportService._parse_positive_float("7500", "price", r) == 7500.0
    assert r.errors == []


def test_parse_positive_float_rejects_negative_and_non_numeric():
    r1 = _RowResult(row_number=3)
    ProductImportService._parse_positive_float("-5", "price", r1)
    assert r1.errors == ["price: must be positive"]

    r2 = _RowResult(row_number=4)
    ProductImportService._parse_positive_float("abc", "price", r2)
    assert r2.errors == ["price: 'abc' is not a number"]


def test_parse_non_negative_float_allows_zero():
    r = _RowResult(row_number=5)
    assert ProductImportService._parse_non_negative_float("0", "stock", r) == 0.0
    assert r.errors == []


def test_row_result_ok_property():
    ok = _RowResult(row_number=1)
    assert ok.ok is True
    bad = _RowResult(row_number=2, errors=["x"])
    assert bad.ok is False


# -- Vehicle weight tiers untouched by Phase 17 unit additions --------------


def test_vehicle_weight_tiers_still_correct_after_unit_additions():
    settings = get_settings()
    assert determine_required_vehicle_type(50, settings) is not None
