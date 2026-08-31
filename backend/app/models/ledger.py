import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, Index, Numeric, String
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.models.base import Base, UUIDMixin
from app.models.enums import LedgerEntryStatus, LedgerTransactionType


class FinancialTransaction(UUIDMixin, Base):
    """The double-entry financial ledger (Phase 10 spec §18-21, §69) —
    supersedes Phase 7-9's simple `transactions` table (`app/models/
    payment.py::Transaction`, kept only for its existing historical rows and
    readers). Every money movement in the platform is one row here, naming
    *both* sides of the movement (`from_account`/`to_account` — Agrosotib's
    take on "double-entry": one row that states both legs, rather than a
    literal two-row debit+credit pair) so `TOTAL DEBIT == TOTAL CREDIT` per
    reference is checkable by construction (`ReconciliationService.
    check_order_balance`).

    **Immutable** — no service ever calls `UPDATE`/`DELETE` on this table.
    A correction is a new row: either a plain new movement, or one with
    `reversal_of_id` pointing back at the row it offsets (and that original
    row's `status` flips to REVERSED — the only field ever touched on an
    existing row, and only to flag it, never to change what it records).
    """

    __tablename__ = "financial_transactions"
    __table_args__ = (
        Index("ix_financial_transactions_reference", "reference_type", "reference_id"),
    )

    transaction_number: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    type: Mapped[LedgerTransactionType] = mapped_column(
        Enum(LedgerTransactionType, name="ledger_transaction_type"), nullable=False, index=True
    )
    # Polymorphic reference (no DB FK, same pattern as admin_actions) — a
    # ledger row can point at an order, payment, refund, or payout.
    reference_type: Mapped[str] = mapped_column(String(30), nullable=False)
    reference_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    from_account: Mapped[str] = mapped_column(String(80), nullable=False)
    to_account: Mapped[str] = mapped_column(String(80), nullable=False)
    amount: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="UZS")
    status: Mapped[LedgerEntryStatus] = mapped_column(
        Enum(LedgerEntryStatus, name="ledger_entry_status"),
        nullable=False,
        default=LedgerEntryStatus.POSTED,
    )
    reversal_of_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("financial_transactions.id", ondelete="SET NULL")
    )
    entry_metadata: Mapped[dict | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )

    reversal_of: Mapped["FinancialTransaction | None"] = relationship(
        remote_side="FinancialTransaction.id"
    )
