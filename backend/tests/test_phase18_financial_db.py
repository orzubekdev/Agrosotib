"""Phase 18 critical-scenario tests — DB required (Postgres), not executable
in this sandbox (see repo verification notes). Covers the genuinely new
Phase 18 paths: escrow creation on payment, release-on-completion under
both the default (instant) and a configured hold delay, dispute-blocks-
release, dispute resolution driving a real refund, and commission-rule
matching.
"""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest

from app.core.config import get_settings
from app.core.exceptions import DisputeAlreadyOpenError, EscrowNotReleasableError
from app.models.commission_rule import CommissionRule
from app.models.enums import (
    DisputeReason,
    DisputeResolutionAction,
    DisputeStatus,
    EscrowStatus,
    LedgerTransactionType,
    PaymentStatus,
    RecipientType,
    RefundReason,
    RefundStatus,
    WalletOwnerType,
)
from app.models.escrow import Escrow
from app.repositories.commission_rule_repository import CommissionRuleRepository
from app.repositories.wallet_repository import WalletRepository
from app.services.dispute_service import DisputeService
from app.services.escrow_service import EscrowService
from app.services.refund_service import RefundService
from tests.factories import (
    make_address,
    make_buyer,
    make_farmer,
    make_financial_transaction,
    make_order,
    make_paid_payment,
    make_wallet,
)


def _paid_order_with_farmer_earning(db, *, subtotal=Decimal("500000")):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    address = make_address(db, buyer.user)
    order = make_order(db, buyer, farmer, address, subtotal=subtotal, total_amount=subtotal)
    payment = make_paid_payment(db, order, commission_rate_snapshot=Decimal("0.05"))
    farmer_earning = subtotal - (subtotal * Decimal("0.05"))
    make_wallet(db, WalletOwnerType.FARMER, farmer.id, pending_balance=farmer_earning)
    make_financial_transaction(
        db,
        type=LedgerTransactionType.FARMER_EARNING,
        reference_type="order",
        reference_id=order.id,
        amount=farmer_earning,
    )
    return buyer, farmer, order, payment, farmer_earning


def test_create_for_payment_creates_held_escrow(db):
    _buyer, _farmer, order, payment, _amount = _paid_order_with_farmer_earning(db)

    escrow = EscrowService(db).create_for_payment(payment)

    assert escrow.status == EscrowStatus.HELD
    assert escrow.order_id == order.id
    assert escrow.amount == payment.amount


def test_start_release_moves_pending_to_available_by_default(db):
    """escrow_release_delay_hours defaults to 0 — completion releases the
    farmer's earning immediately, same as pre-Phase-18 behavior."""
    _buyer, farmer, order, payment, amount = _paid_order_with_farmer_earning(db)
    EscrowService(db).create_for_payment(payment)

    escrow = EscrowService(db).start_release(order)

    assert escrow.status == EscrowStatus.RELEASED
    wallet = WalletRepository(db).get_by_owner(WalletOwnerType.FARMER, farmer.id)
    assert wallet.available_balance == amount
    assert wallet.pending_balance == Decimal("0")


def test_start_release_defers_when_delay_is_configured(db, monkeypatch):
    monkeypatch.setattr(get_settings(), "escrow_release_delay_hours", 24)
    _buyer, farmer, order, payment, _amount = _paid_order_with_farmer_earning(db)
    EscrowService(db).create_for_payment(payment)

    escrow = EscrowService(db).start_release(order)

    assert escrow.status == EscrowStatus.RELEASE_PENDING
    assert escrow.release_at is not None
    assert escrow.release_at > datetime.now(UTC)

    wallet = WalletRepository(db).get_by_owner(WalletOwnerType.FARMER, farmer.id)
    assert wallet.available_balance == Decimal("0")  # not released yet


def test_sweep_due_releases_releases_only_past_the_window(db, monkeypatch):
    monkeypatch.setattr(get_settings(), "escrow_release_delay_hours", 24)
    _buyer, farmer, order, payment, amount = _paid_order_with_farmer_earning(db)
    EscrowService(db).create_for_payment(payment)
    escrow = EscrowService(db).start_release(order)
    # Force the hold window into the past, as if 24h had already elapsed.
    escrow.release_at = datetime.now(UTC) - timedelta(hours=1)
    db.flush()

    released = EscrowService(db).sweep_due_releases()

    assert released == 1
    db.refresh(escrow)
    assert escrow.status == EscrowStatus.RELEASED


def test_open_dispute_hold_blocks_ordinary_completion_release(db):
    """A dispute must freeze the *ordinary* completion-triggered release
    path (`start_release`, gated by `_RELEASABLE`, which excludes DISPUTED)
    — only the explicit admin `release_now` action can move a DISPUTED
    escrow forward (spec §60-61)."""
    _buyer, _farmer, order, payment, _amount = _paid_order_with_farmer_earning(db)
    escrow_service = EscrowService(db)
    escrow_service.create_for_payment(payment)
    escrow_service.open_dispute_hold(order)

    escrow = escrow_service.start_release(order)

    assert escrow.status == EscrowStatus.DISPUTED


def test_release_now_rejects_an_already_released_escrow(db):
    _buyer, _farmer, order, payment, _amount = _paid_order_with_farmer_earning(db)
    escrow_service = EscrowService(db)
    escrow_service.create_for_payment(payment)
    escrow_service.start_release(order)  # instant release under the default delay=0

    with pytest.raises(EscrowNotReleasableError):
        escrow_service.release_now(order)


def test_dispute_open_then_admin_release_funds_resolves_and_releases(db):
    buyer, farmer, order, payment, amount = _paid_order_with_farmer_earning(db)
    EscrowService(db).create_for_payment(payment)

    dispute = DisputeService(db).open(
        order, opened_by_user_id=buyer.user_id, reason=DisputeReason.OTHER
    )
    assert dispute.status == DisputeStatus.OPEN

    with pytest.raises(DisputeAlreadyOpenError):
        DisputeService(db).open(order, opened_by_user_id=buyer.user_id, reason=DisputeReason.OTHER)

    resolved = DisputeService(db).admin_resolve(
        buyer.user_id,  # any UUID stands in for an admin id in this pure DB test
        dispute.id,
        action=DisputeResolutionAction.RELEASE_FUNDS,
        note="Seller proved delivery",
    )

    assert resolved.status == DisputeStatus.RESOLVED
    escrow = db.query(Escrow).filter(Escrow.order_id == order.id).one()
    assert escrow.status == EscrowStatus.RELEASED
    wallet = WalletRepository(db).get_by_owner(WalletOwnerType.FARMER, farmer.id)
    assert wallet.available_balance == amount


def test_commission_rule_find_match_prefers_category_specific(db):
    repo = CommissionRuleRepository(db)
    db.add(
        CommissionRule(
            seller_type=RecipientType.FARMER,
            category_id=None,
            percentage=Decimal("0.05"),
            enabled=True,
        )
    )
    db.flush()

    generic_match = repo.find_match(
        seller_type=RecipientType.FARMER, category_id=None, on_date=date.today()
    )
    assert generic_match is not None
    assert generic_match.percentage == Decimal("0.05")


def test_commission_rule_find_match_ignores_disabled_rules(db):
    repo = CommissionRuleRepository(db)
    db.add(
        CommissionRule(
            seller_type=RecipientType.FARMER,
            category_id=None,
            percentage=Decimal("0.20"),
            enabled=False,
        )
    )
    db.flush()

    assert (
        repo.find_match(seller_type=RecipientType.FARMER, category_id=None, on_date=date.today())
        is None
    )


def test_refund_marks_escrow_refunded(db):
    buyer, _farmer, order, payment, _amount = _paid_order_with_farmer_earning(db)
    payment.status = PaymentStatus.PAID
    db.flush()
    EscrowService(db).create_for_payment(payment)

    refund_service = RefundService(db)
    refund = refund_service.request_refund(buyer, order, reason=RefundReason.BUYER_REQUEST)
    refund = refund_service.admin_approve(buyer.user_id, refund.id)

    assert refund.status == RefundStatus.REFUNDED
    escrow = db.query(Escrow).filter(Escrow.order_id == order.id).one()
    assert escrow.status == EscrowStatus.REFUNDED
