"""Wallet balance management — creation, pending/available transitions,
concurrency-safe row locking (Phase 10 spec §22-26, tests #13-15). DB
required."""

import uuid
from decimal import Decimal

import pytest

from app.core.exceptions import InsufficientBalanceError
from app.models.enums import WalletBalanceField, WalletOwnerType
from app.repositories.wallet_repository import WalletTransactionRepository
from app.services.wallet_service import WalletService


def test_get_or_create_creates_a_zero_balance_wallet(db):
    service = WalletService(db)
    wallet = service.get_or_create(WalletOwnerType.FARMER, uuid.uuid4())
    assert wallet.available_balance == 0
    assert wallet.pending_balance == 0


def test_get_or_create_is_idempotent(db):
    owner_id = uuid.uuid4()
    service = WalletService(db)
    first = service.get_or_create(WalletOwnerType.FARMER, owner_id)
    second = service.get_or_create(WalletOwnerType.FARMER, owner_id)
    assert first.id == second.id


def test_credit_pending_increases_pending_balance(db):
    owner_id = uuid.uuid4()
    service = WalletService(db)
    wallet = service.credit_pending(WalletOwnerType.FARMER, owner_id, Decimal("50000"))
    assert wallet.pending_balance == Decimal("50000")
    assert wallet.available_balance == 0


def test_move_pending_to_available(db):
    owner_id = uuid.uuid4()
    service = WalletService(db)
    service.credit_pending(WalletOwnerType.FARMER, owner_id, Decimal("50000"))
    wallet = service.move_pending_to_available(WalletOwnerType.FARMER, owner_id, Decimal("50000"))
    assert wallet.pending_balance == Decimal("0")
    assert wallet.available_balance == Decimal("50000")


def test_reverse_pending_writes_off_without_going_negative(db):
    owner_id = uuid.uuid4()
    service = WalletService(db)
    service.credit_pending(WalletOwnerType.FARMER, owner_id, Decimal("30000"))
    wallet = service.reverse_pending(WalletOwnerType.FARMER, owner_id, Decimal("50000"))
    assert wallet.pending_balance == Decimal("0")  # clamped, not negative


def test_debit_available_raises_when_insufficient(db):
    owner_id = uuid.uuid4()
    service = WalletService(db)
    service.credit_pending(WalletOwnerType.FARMER, owner_id, Decimal("10000"))
    service.move_pending_to_available(WalletOwnerType.FARMER, owner_id, Decimal("10000"))

    with pytest.raises(InsufficientBalanceError):
        service.debit_available(WalletOwnerType.FARMER, owner_id, Decimal("20000"))


def test_debit_available_succeeds_within_balance(db):
    owner_id = uuid.uuid4()
    service = WalletService(db)
    service.credit_pending(WalletOwnerType.FARMER, owner_id, Decimal("10000"))
    service.move_pending_to_available(WalletOwnerType.FARMER, owner_id, Decimal("10000"))

    wallet = service.debit_available(WalletOwnerType.FARMER, owner_id, Decimal("4000"))
    assert wallet.available_balance == Decimal("6000")


def test_every_balance_change_writes_a_wallet_transaction_row(db):
    owner_id = uuid.uuid4()
    service = WalletService(db)
    wallet = service.credit_pending(WalletOwnerType.FARMER, owner_id, Decimal("1000"))

    entries, total = WalletTransactionRepository(db).list_for_wallet_paginated(wallet.id)
    assert total == 1
    assert entries[0].balance_field == WalletBalanceField.PENDING
    assert entries[0].amount == Decimal("1000")
    assert entries[0].balance_before == 0
    assert entries[0].balance_after == Decimal("1000")


def test_platform_wallet_has_null_owner_id(db):
    service = WalletService(db)
    wallet = service.get_platform_wallet()
    assert wallet.owner_type == WalletOwnerType.PLATFORM
    assert wallet.owner_id is None
