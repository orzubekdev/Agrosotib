"""Wholesale quantity-based pricing (spec §8-10) — backend-authoritative:
the frontend never picks a tier, `calculate_unit_price()` is the single
source of truth both the cart (live display + price_snapshot) and checkout
(the actual charged price) call, so they can never disagree. `Product.price`
stays the fallback for any quantity that doesn't land in a configured tier
(including every product with no tiers at all — most of them)."""

from decimal import Decimal

from app.models.product import Product


def calculate_unit_price(product: Product, quantity: float) -> Decimal:
    applicable = [
        tier
        for tier in product.price_tiers
        if float(tier.min_quantity) <= quantity
        and (tier.max_quantity is None or quantity <= float(tier.max_quantity))
    ]
    if not applicable:
        return Decimal(str(product.price))
    # Tightest qualifying bracket wins, in case overlapping ranges were
    # ever entered by mistake — highest min_quantity among matches.
    best = max(applicable, key=lambda t: float(t.min_quantity))
    return Decimal(str(best.price_per_unit))
