"""Wallet balance management (Phase 10 spec §22-26). Every balance-changing
method row-locks the wallet first (`WalletRepository.lock_by_owner`/`lock`),
held for the rest of the caller's transaction — the same pattern
`DeliveryRequestRepository.lock()` (Phase 8) uses — so two concurrent
balance changes (a payout racing an earning credit, two payout requests)
can never lose an update.
"""

import uuid
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core.exceptions import InsufficientBalanceError
from app.models.enums import WalletBalanceField, WalletOwnerType
from app.models.wallet import Wallet, WalletTransaction
from app.repositories.wallet_repository import WalletRepository, WalletTransactionRepository


class WalletService:
    def __init__(self, db: Session):
        self.db = db
        self.wallets = WalletRepository(db)
        self.wallet_transactions = WalletTransactionRepository(db)

    def get_or_create(self, owner_type: WalletOwnerType, owner_id: uuid.UUID | None) -> Wallet:
        wallet = self.wallets.get_by_owner(owner_type, owner_id)
        if wallet is not None:
            return wallet
        wallet = Wallet(owner_type=owner_type, owner_id=owner_id)
        self.db.add(wallet)
        self.db.flush()
        return wallet

    def get_platform_wallet(self) -> Wallet:
        return self.get_or_create(WalletOwnerType.PLATFORM, None)

    def _lock(self, owner_type: WalletOwnerType, owner_id: uuid.UUID | None) -> Wallet:
        wallet = self.wallets.lock_by_owner(owner_type, owner_id)
        if wallet is not None:
            return wallet
        # First-ever movement for this owner — create then lock. A brand
        # new row is uncontended (no other transaction can see it yet), so
        # this can't race with itself.
        wallet = self.get_or_create(owner_type, owner_id)
        return self.wallets.lock(wallet.id)

    def _log(
        self,
        wallet: Wallet,
        balance_field: WalletBalanceField,
        amount: Decimal,
        before: Decimal,
        after: Decimal,
        *,
        financial_transaction_id: uuid.UUID | None,
        description: str | None,
    ) -> WalletTransaction:
        entry = WalletTransaction(
            wallet_id=wallet.id,
            balance_field=balance_field,
            amount=amount,
            balance_before=before,
            balance_after=after,
            financial_transaction_id=financial_transaction_id,
            description=description,
        )
        self.db.add(entry)
        return entry

    def credit_pending(
        self,
        owner_type: WalletOwnerType,
        owner_id: uuid.UUID | None,
        amount: Decimal,
        *,
        financial_transaction_id: uuid.UUID | None = None,
        description: str | None = None,
    ) -> Wallet:
        """A farmer/driver earning becomes real (money collected/delivery
        made) but isn't withdrawable yet (spec §23-24)."""
        wallet = self._lock(owner_type, owner_id)
        before = Decimal(str(wallet.pending_balance))
        wallet.pending_balance = before + amount
        self._log(
            wallet,
            WalletBalanceField.PENDING,
            amount,
            before,
            wallet.pending_balance,
            financial_transaction_id=financial_transaction_id,
            description=description,
        )
        self.db.flush()
        return wallet

    def move_pending_to_available(
        self,
        owner_type: WalletOwnerType,
        owner_id: uuid.UUID | None,
        amount: Decimal,
        *,
        financial_transaction_id: uuid.UUID | None = None,
        description: str | None = None,
    ) -> Wallet:
        """Order/delivery completed — the earning is now withdrawable."""
        wallet = self._lock(owner_type, owner_id)
        pending_before = Decimal(str(wallet.pending_balance))
        wallet.pending_balance = pending_before - amount
        self._log(
            wallet,
            WalletBalanceField.PENDING,
            -amount,
            pending_before,
            wallet.pending_balance,
            financial_transaction_id=financial_transaction_id,
            description=description,
        )
        available_before = Decimal(str(wallet.available_balance))
        wallet.available_balance = available_before + amount
        self._log(
            wallet,
            WalletBalanceField.AVAILABLE,
            amount,
            available_before,
            wallet.available_balance,
            financial_transaction_id=financial_transaction_id,
            description=description,
        )
        self.db.flush()
        return wallet

    def reverse_pending(
        self,
        owner_type: WalletOwnerType,
        owner_id: uuid.UUID | None,
        amount: Decimal,
        *,
        financial_transaction_id: uuid.UUID | None = None,
        description: str | None = None,
    ) -> Wallet:
        """The order was cancelled before completion — the pending earning
        never becomes available and is written back off (clamped at zero —
        it should never go negative if the crediting side is correct, but
        the floor guards against any accounting drift instead of raising)."""
        wallet = self._lock(owner_type, owner_id)
        before = Decimal(str(wallet.pending_balance))
        wallet.pending_balance = max(Decimal("0"), before - amount)
        self._log(
            wallet,
            WalletBalanceField.PENDING,
            -amount,
            before,
            wallet.pending_balance,
            financial_transaction_id=financial_transaction_id,
            description=description,
        )
        self.db.flush()
        return wallet

    def debit_available(
        self,
        owner_type: WalletOwnerType,
        owner_id: uuid.UUID | None,
        amount: Decimal,
        *,
        financial_transaction_id: uuid.UUID | None = None,
        description: str | None = None,
        allow_negative: bool = False,
    ) -> Wallet:
        """Payouts, and refund clawbacks against an already-available
        earning. `allow_negative` exists only for the rare post-completion
        refund clawback (spec §33-36) — a real bank-debt/collections flow is
        out of scope for this MVP, so the wallet is simply allowed to go
        negative rather than silently under-refunding the buyer."""
        wallet = self._lock(owner_type, owner_id)
        before = Decimal(str(wallet.available_balance))
        if not allow_negative and before < amount:
            raise InsufficientBalanceError("Wallet does not have enough available balance")
        wallet.available_balance = before - amount
        self._log(
            wallet,
            WalletBalanceField.AVAILABLE,
            -amount,
            before,
            wallet.available_balance,
            financial_transaction_id=financial_transaction_id,
            description=description,
        )
        self.db.flush()
        return wallet

    def credit_available(
        self,
        owner_type: WalletOwnerType,
        owner_id: uuid.UUID | None,
        amount: Decimal,
        *,
        financial_transaction_id: uuid.UUID | None = None,
        description: str | None = None,
    ) -> Wallet:
        """Direct available-balance credit — used for the PLATFORM wallet's
        own bookkeeping (commission/delivery-margin revenue lands straight
        in AVAILABLE; it was never anyone else's "pending" earning)."""
        wallet = self._lock(owner_type, owner_id)
        before = Decimal(str(wallet.available_balance))
        wallet.available_balance = before + amount
        self._log(
            wallet,
            WalletBalanceField.AVAILABLE,
            amount,
            before,
            wallet.available_balance,
            financial_transaction_id=financial_transaction_id,
            description=description,
        )
        self.db.flush()
        return wallet
