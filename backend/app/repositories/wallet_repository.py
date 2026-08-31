import uuid
from datetime import datetime

from sqlalchemy import func, select

from app.models.enums import WalletBalanceField, WalletOwnerType
from app.models.wallet import Wallet, WalletTransaction
from app.repositories.base import BaseRepository


class WalletRepository(BaseRepository[Wallet]):
    model = Wallet

    def get_by_owner(
        self, owner_type: WalletOwnerType, owner_id: uuid.UUID | None
    ) -> Wallet | None:
        return self.db.scalars(
            select(Wallet).where(Wallet.owner_type == owner_type, Wallet.owner_id == owner_id)
        ).first()

    def lock_by_owner(
        self, owner_type: WalletOwnerType, owner_id: uuid.UUID | None
    ) -> Wallet | None:
        """`SELECT ... FOR UPDATE` (Phase 10 spec §26) — held for the rest of
        the caller's transaction. Every balance-changing `WalletService`
        method locks the row first, so two concurrent payouts (or an
        earning-credit racing a payout) can never lose an update."""
        stmt = (
            select(Wallet)
            .where(Wallet.owner_type == owner_type, Wallet.owner_id == owner_id)
            .with_for_update()
        )
        return self.db.scalars(stmt).first()

    def lock(self, wallet_id: uuid.UUID) -> Wallet | None:
        stmt = select(Wallet).where(Wallet.id == wallet_id).with_for_update()
        return self.db.scalars(stmt).first()


class WalletTransactionRepository(BaseRepository[WalletTransaction]):
    model = WalletTransaction

    def list_for_wallet_paginated(
        self,
        wallet_id: uuid.UUID,
        *,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[WalletTransaction], int]:
        base = select(WalletTransaction).where(WalletTransaction.wallet_id == wallet_id)
        if date_from is not None:
            base = base.where(WalletTransaction.created_at >= date_from)
        if date_to is not None:
            base = base.where(WalletTransaction.created_at <= date_to)

        total = self.db.scalar(select(func.count()).select_from(base.subquery())) or 0
        items = list(
            self.db.scalars(
                base.order_by(WalletTransaction.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return items, total

    def sum_credits_in_window(
        self, wallet_id: uuid.UUID, *, balance_field: WalletBalanceField, since: datetime
    ) -> float:
        """Period earnings (today/week/month) for a farmer/driver dashboard
        — sums positive (credit) wallet_transactions rows since `since`."""
        stmt = select(func.coalesce(func.sum(WalletTransaction.amount), 0)).where(
            WalletTransaction.wallet_id == wallet_id,
            WalletTransaction.balance_field == balance_field,
            WalletTransaction.amount > 0,
            WalletTransaction.created_at >= since,
        )
        return self.db.scalar(stmt) or 0
