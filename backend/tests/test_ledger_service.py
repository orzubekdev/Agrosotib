"""Double-entry ledger — creation, transaction_number uniqueness, reversal
(immutability), reference lookup (Phase 10 spec §18-21, tests #16-17). DB
required."""

import uuid
from decimal import Decimal

from app.models.enums import LedgerEntryStatus, LedgerTransactionType
from app.services.ledger_service import LedgerService, account_for


def test_record_creates_a_posted_entry(db):
    order_id = uuid.uuid4()
    entry = LedgerService(db).record(
        type=LedgerTransactionType.BUYER_PAYMENT,
        reference_type="order",
        reference_id=order_id,
        from_account=account_for("BUYER", uuid.uuid4()),
        to_account=account_for("PLATFORM"),
        amount=Decimal("100000"),
    )
    assert entry.status == LedgerEntryStatus.POSTED
    assert entry.transaction_number.startswith("TXN-")


def test_transaction_numbers_are_unique(db):
    ledger = LedgerService(db)
    order_id = uuid.uuid4()
    a = ledger.record(
        type=LedgerTransactionType.BUYER_PAYMENT,
        reference_type="order",
        reference_id=order_id,
        from_account="BUYER:x",
        to_account="PLATFORM",
        amount=Decimal("1000"),
    )
    b = ledger.record(
        type=LedgerTransactionType.BUYER_PAYMENT,
        reference_type="order",
        reference_id=order_id,
        from_account="BUYER:x",
        to_account="PLATFORM",
        amount=Decimal("1000"),
    )
    assert a.transaction_number != b.transaction_number


def test_reverse_flips_original_status_and_swaps_accounts(db):
    ledger = LedgerService(db)
    order_id = uuid.uuid4()
    original = ledger.record(
        type=LedgerTransactionType.REFUND,
        reference_type="order",
        reference_id=order_id,
        from_account="PLATFORM",
        to_account="BUYER:x",
        amount=Decimal("5000"),
    )

    reversal = ledger.reverse(original, reason="test correction")

    assert original.status == LedgerEntryStatus.REVERSED
    assert reversal.status == LedgerEntryStatus.POSTED
    assert reversal.from_account == original.to_account
    assert reversal.to_account == original.from_account
    assert reversal.amount == original.amount
    assert reversal.reversal_of_id == original.id


def test_original_entry_fields_never_change_on_reversal(db):
    """Immutability (spec §21) — only `status` may change on an existing
    row; amount/accounts/type are frozen at creation."""
    ledger = LedgerService(db)
    order_id = uuid.uuid4()
    original = ledger.record(
        type=LedgerTransactionType.REFUND,
        reference_type="order",
        reference_id=order_id,
        from_account="PLATFORM",
        to_account="BUYER:x",
        amount=Decimal("5000"),
    )
    original_amount = original.amount
    original_from = original.from_account

    ledger.reverse(original)

    assert original.amount == original_amount
    assert original.from_account == original_from


def test_list_by_reference_returns_all_entries_for_one_order(db):
    ledger = LedgerService(db)
    order_id = uuid.uuid4()
    other_order_id = uuid.uuid4()
    ledger.record(
        type=LedgerTransactionType.BUYER_PAYMENT,
        reference_type="order",
        reference_id=order_id,
        from_account="BUYER:x",
        to_account="PLATFORM",
        amount=Decimal("1000"),
    )
    ledger.record(
        type=LedgerTransactionType.BUYER_PAYMENT,
        reference_type="order",
        reference_id=other_order_id,
        from_account="BUYER:y",
        to_account="PLATFORM",
        amount=Decimal("2000"),
    )

    entries = ledger.transactions.list_by_reference(reference_type="order", reference_id=order_id)
    assert len(entries) == 1
    assert entries[0].reference_id == order_id


def test_account_for_formats_owner_and_platform():
    owner_id = uuid.uuid4()
    assert account_for("FARMER", owner_id) == f"FARMER:{owner_id}"
    assert account_for("PLATFORM") == "PLATFORM"
    assert account_for("PLATFORM", None) == "PLATFORM"
