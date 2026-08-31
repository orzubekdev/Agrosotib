import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.models.base import Base, TimestampMixin, UUIDMixin
from app.models.enums import WalletBalanceField, WalletOwnerType


class Wallet(UUIDMixin, TimestampMixin, Base):
    """One wallet per (owner_type, owner_id) — `owner_id` is the
    `farmer_profiles.id`/`driver_profiles.id` (not `user_id`, matching every
    other earnings-facing table in this schema), or NULL for the single
    PLATFORM wallet. `available_balance` is what a payout can actually draw
    down; `pending_balance` is earnings not yet released (Phase 10 spec
    §22-24) — an order's farmer/driver cut moves pending -> available only
    once that order (or delivery) actually completes.
    """

    __tablename__ = "wallets"
    __table_args__ = (
        UniqueConstraint("owner_type", "owner_id", name="uq_wallets_owner"),
        CheckConstraint("available_balance >= 0", name="available_balance_non_negative"),
        CheckConstraint("pending_balance >= 0", name="pending_balance_non_negative"),
    )

    owner_type: Mapped[WalletOwnerType] = mapped_column(
        Enum(WalletOwnerType, name="wallet_owner_type"), nullable=False, index=True
    )
    # Nullable: the platform wallet is a singleton with no owning profile row.
    owner_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="UZS")
    available_balance: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False, default=0)
    pending_balance: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False, default=0)

    transactions: Mapped[list["WalletTransaction"]] = relationship(
        back_populates="wallet", cascade="all, delete-orphan", passive_deletes=True
    )


class WalletTransaction(UUIDMixin, Base):
    """Append-only per-wallet balance change log (Phase 10 spec §25-26) —
    every `Wallet.available_balance`/`pending_balance` write goes through
    `WalletService`, which always writes one of these in the same DB
    transaction, row-locking the wallet first (`SELECT ... FOR UPDATE`) so
    two concurrent balance changes can never lose an update.
    """

    __tablename__ = "wallet_transactions"

    wallet_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("wallets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    balance_field: Mapped[WalletBalanceField] = mapped_column(
        Enum(WalletBalanceField, name="wallet_balance_field"), nullable=False
    )
    # Signed: positive = credit, negative = debit.
    amount: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    balance_before: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    balance_after: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    # Points at the FinancialTransaction that caused this wallet movement —
    # no DB FK (financial_transactions is referenced polymorphically
    # elsewhere too; kept as a plain UUID for the same reason admin_actions'
    # entity_id is unenforced).
    financial_transaction_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    description: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )

    wallet: Mapped["Wallet"] = relationship(back_populates="transactions")
