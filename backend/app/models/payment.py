import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.models.base import Base, TimestampMixin, UUIDMixin
from app.models.enums import PaymentMethod, PaymentProviderName, PaymentStatus, TransactionType


class Payment(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "payments"
    __table_args__ = (
        CheckConstraint("amount > 0", name="amount_positive"),
        CheckConstraint("refunded_amount >= 0", name="refunded_amount_non_negative"),
        UniqueConstraint("buyer_id", "idempotency_key", name="uq_payments_buyer_idempotency"),
    )

    order_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("orders.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    # Denormalized from Order for the admin finance list (spec §4) — avoids a
    # join for the common "all payments in this checkout group" query.
    order_group_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("order_groups.id", ondelete="SET NULL")
    )
    buyer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("buyer_profiles.id", ondelete="RESTRICT"), nullable=False
    )
    amount: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="UZS")
    provider: Mapped[PaymentProviderName] = mapped_column(
        Enum(PaymentProviderName, name="payment_provider"),
        nullable=False,
        default=PaymentProviderName.MOCK,
    )
    payment_method: Mapped[PaymentMethod] = mapped_column(
        Enum(PaymentMethod, name="payment_method"), nullable=False, default=PaymentMethod.MOCK
    )
    # Spec §4 calls this `provider_payment_id` — kept as the pre-existing
    # `provider_transaction_id` name (Phase 7) to avoid an unnecessary
    # rename migration; same field, same meaning.
    provider_transaction_id: Mapped[str | None] = mapped_column(String(255))
    status: Mapped[PaymentStatus] = mapped_column(
        Enum(PaymentStatus, name="payment_status"), nullable=False, default=PaymentStatus.PENDING
    )
    # Idempotency-Key header (spec §10) — unique per buyer, so a retried
    # request with the same key always resolves to the same Payment row
    # instead of creating a duplicate charge attempt.
    idempotency_key: Mapped[str | None] = mapped_column(String(100))
    refunded_amount: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False, default=0)
    # Spec §42 — the platform commission rate actually applied to this
    # payment, frozen at creation time. If the global rate (or a matching
    # CommissionRule) changes later, this payment's own economics — and
    # any future refund clawback math against it — never silently drift.
    commission_rate_snapshot: Mapped[float | None] = mapped_column(Numeric(5, 4))
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    failed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    order: Mapped["Order"] = relationship(back_populates="payments")
    order_group: Mapped["OrderGroup | None"] = relationship()
    buyer: Mapped["BuyerProfile"] = relationship()
    transactions: Mapped[list["Transaction"]] = relationship(back_populates="payment")
    attempts: Mapped[list["PaymentAttempt"]] = relationship(
        back_populates="payment", cascade="all, delete-orphan", passive_deletes=True
    )


class Transaction(UUIDMixin, Base):
    """Append-only financial ledger (Phase 7-9). **Superseded by
    `app.models.ledger.FinancialTransaction` as of Phase 10** — the richer
    double-entry ledger every new money-movement is posted to. This table
    keeps receiving its original Phase 7-9 writes unchanged (so nothing that
    already reads it, e.g. `docs/database.md` §5's ledger examples, breaks)
    but is no longer the source of truth for any new feature; new code
    should use `FinancialTransaction`/`Wallet` instead. Rows are never
    updated or deleted — corrections are made with a new offsetting row
    (e.g. type=REFUND)."""

    __tablename__ = "transactions"

    payment_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("payments.id", ondelete="SET NULL")
    )
    order_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("orders.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    type: Mapped[TransactionType] = mapped_column(
        Enum(TransactionType, name="transaction_type"), nullable=False
    )
    amount: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="UZS")
    description: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    payment: Mapped["Payment | None"] = relationship(back_populates="transactions")
    order: Mapped["Order"] = relationship()


class PaymentAttempt(UUIDMixin, Base):
    """One row per provider call a `Payment` makes (Phase 10 spec §16-17) —
    a `Payment` can span several attempts (first try fails, retry
    succeeds); this is the history `PaymentService.retry()` builds up,
    distinct from `Payment` itself which reflects only the *current* state.
    """

    __tablename__ = "payment_attempts"
    __table_args__ = (
        UniqueConstraint("payment_id", "attempt_number", name="uq_payment_attempts_number"),
    )

    payment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("payments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    attempt_number: Mapped[int] = mapped_column(Integer, nullable=False)
    provider: Mapped[PaymentProviderName] = mapped_column(
        Enum(PaymentProviderName, name="payment_provider"), nullable=False
    )
    provider_payment_id: Mapped[str | None] = mapped_column(String(255))
    amount: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="UZS")
    status: Mapped[PaymentStatus] = mapped_column(
        Enum(PaymentStatus, name="payment_status"), nullable=False
    )
    error_code: Mapped[str | None] = mapped_column(String(50))
    error_message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    payment: Mapped["Payment"] = relationship(back_populates="attempts")


class PaymentWebhook(UUIDMixin, Base):
    """Every inbound provider webhook call, signature-verified and stored
    before being acted on (Phase 10 spec §11-13). `(provider, event_id)` is
    unique so a provider's at-least-once retry delivery can never apply the
    same event twice — `PaymentService.handle_webhook()` checks this table
    first and short-circuits to a 200 if the event_id has already been
    recorded, without touching the Payment a second time.
    """

    __tablename__ = "payment_webhooks"
    __table_args__ = (UniqueConstraint("provider", "event_id", name="uq_payment_webhooks_event"),)

    provider: Mapped[PaymentProviderName] = mapped_column(
        Enum(PaymentProviderName, name="payment_provider"), nullable=False
    )
    event_id: Mapped[str] = mapped_column(String(255), nullable=False)
    event_type: Mapped[str] = mapped_column(String(50), nullable=False)
    provider_payment_id: Mapped[str | None] = mapped_column(String(255))
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False)
    signature_valid: Mapped[bool] = mapped_column(nullable=False)
    processed: Mapped[bool] = mapped_column(nullable=False, default=False)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
