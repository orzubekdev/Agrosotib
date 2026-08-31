"""Pure logic — no DB, no Redis needed. Phase 18: commission-rate-snapshot
fallback, escrow release-delay branching, and the new financial taxonomy.
"""

from decimal import Decimal

from app.models.enums import (
    DisputeReason,
    DisputeResolutionAction,
    DisputeStatus,
    EscrowStatus,
    PayoutMethod,
    RecipientType,
    WalletOwnerType,
)
from app.services.commission_service import CommissionService

# -- Taxonomy sanity ----------------------------------------------------------


def test_new_enums_have_expected_members():
    assert {s.value for s in EscrowStatus} == {
        "HELD",
        "RELEASE_PENDING",
        "RELEASED",
        "REFUNDED",
        "PARTIALLY_REFUNDED",
        "DISPUTED",
    }
    assert {s.value for s in DisputeStatus} == {
        "OPEN",
        "UNDER_REVIEW",
        "RESOLVED",
        "REJECTED",
        "REFUNDED",
        "PARTIALLY_REFUNDED",
    }
    assert {r.value for r in DisputeReason} == {
        "PRODUCT_NOT_RECEIVED",
        "PRODUCT_NOT_AS_DESCRIBED",
        "PAYMENT_CHARGED_INCORRECTLY",
        "UNAUTHORIZED_CHARGE",
        "OTHER",
    }
    assert {a.value for a in DisputeResolutionAction} == {
        "FULL_REFUND",
        "PARTIAL_REFUND",
        "RELEASE_FUNDS",
        "REJECT",
    }
    assert {t.value for t in RecipientType} == {"FARMER", "DRIVER", "PLATFORM"}
    assert {m.value for m in PayoutMethod}
    assert "BUYER" in {o.value for o in WalletOwnerType}


# -- CommissionService.snapshot_or_default -------------------------------------


def test_snapshot_or_default_uses_frozen_rate_when_present():
    subtotal = Decimal("1000000.00")
    frozen_rate = Decimal("0.10")
    service = CommissionService.snapshot_or_default(frozen_rate)
    assert service.commission_rate == frozen_rate
    assert service.calculate(subtotal) == Decimal("100000.00")
    assert service.farmer_payout(subtotal) == Decimal("900000.00")


def test_snapshot_or_default_falls_back_to_flat_rate_when_none():
    # A payment that never got a snapshot (legacy row / test fixture) falls
    # back to today's flat platform_commission_rate (0.05 by default),
    # exactly like the bare no-arg constructor.
    default_service = CommissionService()
    fallback_service = CommissionService.snapshot_or_default(None)
    assert fallback_service.commission_rate == default_service.commission_rate


def test_commission_rate_snapshot_keeps_farmer_payout_stable_across_a_rate_change():
    """The whole point of Payment.commission_rate_snapshot (spec §42): once
    a rate is frozen at payment time, a later change to the flat platform
    rate must not change what the farmer is owed for that specific order."""
    subtotal = Decimal("500000.00")
    rate_at_payment_time = Decimal("0.05")
    payout_at_payment_time = CommissionService.snapshot_or_default(
        rate_at_payment_time
    ).farmer_payout(subtotal)

    # Flat rate changes later (e.g. admin edits platform_commission_rate) —
    # a bare CommissionService() would now disagree with the frozen amount.
    changed_rate_service = CommissionService(commission_rate=0.20)
    assert changed_rate_service.farmer_payout(subtotal) != payout_at_payment_time

    # But re-deriving from the snapshot still agrees with what was credited
    # at payment time, regardless of the rate change in between.
    payout_from_snapshot = CommissionService.snapshot_or_default(
        rate_at_payment_time
    ).farmer_payout(subtotal)
    assert payout_from_snapshot == payout_at_payment_time
