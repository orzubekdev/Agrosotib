"""Double-entry financial ledger (Phase 10 spec §18-21, §69). Every money
movement in the platform is recorded here as one `FinancialTransaction` row
naming both sides of the movement — see that model's docstring for why one
row (not a literal two-row debit/credit pair) satisfies "double-entry" for
this system's purposes, and why the table is treated as immutable.
"""

import uuid
from decimal import Decimal

from sqlalchemy.orm import Session

from app.models.enums import LedgerEntryStatus, LedgerTransactionType
from app.models.ledger import FinancialTransaction
from app.repositories.ledger_repository import FinancialTransactionRepository

PLATFORM_ACCOUNT = "PLATFORM"


def account_for(owner_type: str, owner_id: uuid.UUID | None = None) -> str:
    """Canonical account name — `"PLATFORM"`, `"BUYER:{id}"`,
    `"FARMER:{id}"`, `"DRIVER:{id}"` — one shared formatter so every
    caller's ledger rows agree on the same string for the same real-world
    account."""
    if owner_id is None:
        return owner_type
    return f"{owner_type}:{owner_id}"


class LedgerService:
    def __init__(self, db: Session):
        self.db = db
        self.transactions = FinancialTransactionRepository(db)

    def _generate_number(self) -> str:
        return f"TXN-{uuid.uuid4().hex[:12].upper()}"

    def record(
        self,
        *,
        type: LedgerTransactionType,
        reference_type: str,
        reference_id: uuid.UUID,
        from_account: str,
        to_account: str,
        amount: Decimal,
        currency: str = "UZS",
        metadata: dict | None = None,
    ) -> FinancialTransaction:
        entry = FinancialTransaction(
            transaction_number=self._generate_number(),
            type=type,
            reference_type=reference_type,
            reference_id=reference_id,
            from_account=from_account,
            to_account=to_account,
            amount=amount,
            currency=currency,
            status=LedgerEntryStatus.POSTED,
            entry_metadata=metadata,
        )
        return self.transactions.create(entry)

    def reverse(
        self, entry: FinancialTransaction, *, reason: str | None = None
    ) -> FinancialTransaction:
        """A new row with accounts swapped, referencing the original (spec
        §21) — the original row's own fields are never rewritten, only its
        `status` flag flips to REVERSED for query convenience."""
        reversal = FinancialTransaction(
            transaction_number=self._generate_number(),
            type=entry.type,
            reference_type=entry.reference_type,
            reference_id=entry.reference_id,
            from_account=entry.to_account,
            to_account=entry.from_account,
            amount=entry.amount,
            currency=entry.currency,
            status=LedgerEntryStatus.POSTED,
            reversal_of_id=entry.id,
            entry_metadata={"reason": reason} if reason else None,
        )
        self.transactions.create(reversal)
        entry.status = LedgerEntryStatus.REVERSED
        self.db.flush()
        return reversal
