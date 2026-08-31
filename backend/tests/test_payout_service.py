"""Farmer/driver payout requests + admin processing (Phase 10 spec §37-41,
tests #22-24). DB required."""

import uuid
from decimal import Decimal

import pytest

from app.core.config import get_settings
from app.core.exceptions import (
    InsufficientBalanceError,
    InvalidPayoutAmountError,
    PayoutAmountTooLowError,
)
from app.models.enums import PayoutStatus, WalletOwnerType
from app.services.payout_service import PayoutService
from app.services.wallet_service import WalletService


def _funded_farmer(db, amount: Decimal) -> uuid.UUID:
    farmer_id = uuid.uuid4()
    wallets = WalletService(db)
    wallets.credit_pending(WalletOwnerType.FARMER, farmer_id, amount)
    wallets.move_pending_to_available(WalletOwnerType.FARMER, farmer_id, amount)
    return farmer_id


def test_request_payout_debits_available_balance(db):
    farmer_id = _funded_farmer(db, Decimal("200000"))
    payout = PayoutService(db).request(
        WalletOwnerType.FARMER,
        farmer_id,
        user_id=uuid.uuid4(),
        amount=Decimal("100000"),
        destination="8600 1111 2222 3333",
    )
    assert payout.status == PayoutStatus.PENDING

    wallet = WalletService(db).get_or_create(WalletOwnerType.FARMER, farmer_id)
    assert wallet.available_balance == Decimal("100000")


def test_request_payout_below_minimum_is_rejected(db):
    min_amount = get_settings().min_payout_amount
    farmer_id = _funded_farmer(db, Decimal(str(min_amount * 2)))
    with pytest.raises(PayoutAmountTooLowError):
        PayoutService(db).request(
            WalletOwnerType.FARMER,
            farmer_id,
            user_id=uuid.uuid4(),
            amount=Decimal("1"),
            destination="dest",
        )


def test_request_payout_exceeding_balance_is_rejected(db):
    farmer_id = _funded_farmer(db, Decimal("60000"))
    with pytest.raises(InsufficientBalanceError):
        PayoutService(db).request(
            WalletOwnerType.FARMER,
            farmer_id,
            user_id=uuid.uuid4(),
            amount=Decimal("1000000"),
            destination="dest",
        )


def test_request_payout_zero_or_negative_amount_is_rejected(db):
    farmer_id = _funded_farmer(db, Decimal("200000"))
    with pytest.raises(InvalidPayoutAmountError):
        PayoutService(db).request(
            WalletOwnerType.FARMER,
            farmer_id,
            user_id=uuid.uuid4(),
            amount=Decimal("0"),
            destination="dest",
        )


def test_admin_complete_marks_payout_done(db):
    farmer_id = _funded_farmer(db, Decimal("200000"))
    service = PayoutService(db)
    payout = service.request(
        WalletOwnerType.FARMER,
        farmer_id,
        user_id=uuid.uuid4(),
        amount=Decimal("100000"),
        destination="dest",
    )
    completed = service.admin_complete(uuid.uuid4(), payout.id, user_id=uuid.uuid4())
    assert completed.status == PayoutStatus.COMPLETED
    assert completed.processed_at is not None


def test_admin_fail_refunds_the_debited_amount(db):
    farmer_id = _funded_farmer(db, Decimal("200000"))
    service = PayoutService(db)
    payout = service.request(
        WalletOwnerType.FARMER,
        farmer_id,
        user_id=uuid.uuid4(),
        amount=Decimal("100000"),
        destination="dest",
    )
    wallet_after_request = WalletService(db).get_or_create(WalletOwnerType.FARMER, farmer_id)
    assert wallet_after_request.available_balance == Decimal("100000")

    failed = service.admin_fail(
        uuid.uuid4(), payout.id, user_id=uuid.uuid4(), reason="Bank rejected"
    )
    assert failed.status == PayoutStatus.FAILED

    wallet_after_fail = WalletService(db).get_or_create(WalletOwnerType.FARMER, farmer_id)
    assert wallet_after_fail.available_balance == Decimal("200000")  # refunded back
