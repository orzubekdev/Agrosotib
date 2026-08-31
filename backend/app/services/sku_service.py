"""Backend-generated product SKU (spec §66-67) — never client-supplied.
Format: {SKU_PREFIX}-{region_code}-{product_code}-{seq}, e.g.
AGR-SAM-TOM-0001. Pure, no DB writes — the caller (`ProductService.create`)
persists the returned string."""

import re
import unicodedata
import uuid

from app.core.config import Settings
from app.repositories.product_repository import ProductRepository
from app.utils.uzbek_transliteration import cyrillic_to_latin, is_cyrillic


def _code(text: str, length: int = 3) -> str:
    """Transliterates Cyrillic to Latin first (plain ASCII-folding alone
    drops Cyrillic entirely — it has no NFKD decomposition into ASCII
    approximations the way accented Latin does, so a Cyrillic product
    name would otherwise always fall back to "XXX"), then ASCII-folds any
    remaining diacritics, keeps letters only, uppercases, and pads/
    truncates to `length`."""
    if is_cyrillic(text):
        text = cyrillic_to_latin(text)
    normalized = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    letters = re.sub(r"[^A-Za-z]", "", normalized).upper()
    return (letters + "XXX")[:length]


def generate_sku(
    products: ProductRepository, *, name: str, region: str | None, settings: Settings
) -> str:
    region_code = _code(region or "GEN")
    product_code = _code(name)
    base = f"{settings.sku_prefix}-{region_code}-{product_code}"
    for seq in range(1, 10000):
        candidate = f"{base}-{seq:04d}"
        if not products.sku_exists(candidate):
            return candidate
    # Exhausted 9999 sequence numbers for this exact region+product
    # combination — astronomically unlikely, but fall back to a random
    # suffix rather than looping forever or raising.
    return f"{base}-{uuid.uuid4().hex[:6].upper()}"
