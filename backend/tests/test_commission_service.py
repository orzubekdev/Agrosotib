"""Pure logic — no DB needed. Commission calc (Phase 7 spec §30, test #22)."""

from decimal import Decimal

from app.services.commission_service import CommissionService


def test_default_rate_comes_from_settings():
    service = CommissionService()
    assert service.commission_rate == Decimal("0.05")


def test_calculate_rounds_to_two_decimals():
    service = CommissionService(commission_rate=0.07)
    commission = service.calculate(Decimal("1000000"))
    assert commission == Decimal("70000.00")


def test_farmer_payout_is_subtotal_minus_commission():
    service = CommissionService(commission_rate=0.07)
    subtotal = Decimal("1000000")
    payout = service.farmer_payout(subtotal)
    assert payout == Decimal("930000.00")
    assert payout + service.calculate(subtotal) == subtotal


def test_custom_rate_overrides_settings_default():
    service = CommissionService(commission_rate=0.10)
    assert service.calculate(Decimal("500000")) == Decimal("50000.00")


def test_zero_rate_is_not_treated_as_unset():
    """Regression: `commission_rate or default` would silently fall back to
    the settings default for an explicit 0.0 rate, since 0.0 is falsy."""
    service = CommissionService(commission_rate=0.0)
    assert service.commission_rate == Decimal("0")
    assert service.calculate(Decimal("500000")) == Decimal("0.00")
