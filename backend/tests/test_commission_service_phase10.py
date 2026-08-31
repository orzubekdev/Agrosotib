"""Pure logic — no DB needed. Driver payout split + the shared rounding
helper (Phase 10 spec §29, §49, test #10 commission)."""

from decimal import Decimal

from app.services.commission_service import driver_payout_split, round_money


def test_round_money_uses_round_half_up():
    assert round_money(Decimal("10.005")) == Decimal("10.01")
    assert round_money(Decimal("10.004")) == Decimal("10.00")


def test_driver_payout_split_default_percentage():
    driver_share, platform_margin = driver_payout_split(Decimal("70000"))
    assert driver_share == Decimal("59500.00")  # 85%
    assert platform_margin == Decimal("10500.00")
    assert driver_share + platform_margin == Decimal("70000.00")


def test_driver_payout_split_custom_percentage():
    driver_share, platform_margin = driver_payout_split(
        Decimal("100000"), driver_payout_percentage=0.5
    )
    assert driver_share == Decimal("50000.00")
    assert platform_margin == Decimal("50000.00")


def test_driver_payout_split_zero_fee():
    driver_share, platform_margin = driver_payout_split(Decimal("0"))
    assert driver_share == Decimal("0.00")
    assert platform_margin == Decimal("0.00")
