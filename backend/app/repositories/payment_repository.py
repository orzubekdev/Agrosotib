import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import func, select

from app.models.enums import PaymentStatus, TransactionType
from app.models.payment import Payment, PaymentAttempt, PaymentWebhook, Transaction
from app.repositories.base import BaseRepository


class PaymentRepository(BaseRepository[Payment]):
    model = Payment

    def get_by_order(self, order_id: uuid.UUID) -> Payment | None:
        """One order can have more than one Payment row over time (a FAILED
        attempt followed by a retry) — the most recent one is the current
        state of "the" payment for that order."""
        return self.db.scalars(
            select(Payment).where(Payment.order_id == order_id).order_by(Payment.created_at.desc())
        ).first()

    def get_by_idempotency_key(self, buyer_id: uuid.UUID, idempotency_key: str) -> Payment | None:
        """Phase 10 spec §10 — a retried `POST .../pay` with the same
        `Idempotency-Key` returns the original Payment instead of creating a
        second charge attempt."""
        return self.db.scalars(
            select(Payment).where(
                Payment.buyer_id == buyer_id, Payment.idempotency_key == idempotency_key
            )
        ).first()

    def list_paginated(
        self,
        *,
        status: PaymentStatus | None = None,
        buyer_id: uuid.UUID | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Payment], int]:
        """Admin payment list (Phase 10 spec §43)."""
        base = select(Payment)
        if status is not None:
            base = base.where(Payment.status == status)
        if buyer_id is not None:
            base = base.where(Payment.buyer_id == buyer_id)
        if date_from is not None:
            base = base.where(Payment.created_at >= date_from)
        if date_to is not None:
            base = base.where(Payment.created_at <= date_to)

        total = self.db.scalar(select(func.count()).select_from(base.subquery())) or 0
        items = list(
            self.db.scalars(
                base.order_by(Payment.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return items, total

    def list_stale_processing(self, *, older_than: datetime, limit: int = 200) -> list[Payment]:
        """`jobs.payment_timeout_check` (Phase 18 spec §66, §133) — payments
        stuck PROCESSING (provider accepted the charge but never confirmed
        it, and no webhook ever landed) past `payment_verify_after_seconds`."""
        stmt = (
            select(Payment)
            .where(Payment.status == PaymentStatus.PROCESSING, Payment.created_at <= older_than)
            .limit(limit)
        )
        return list(self.db.scalars(stmt))

    def count_by_buyer(self, buyer_id: uuid.UUID) -> int:
        return (
            self.db.scalar(
                select(func.count()).select_from(Payment).where(Payment.buyer_id == buyer_id)
            )
            or 0
        )


class PaymentAttemptRepository(BaseRepository[PaymentAttempt]):
    model = PaymentAttempt

    def list_by_payment(self, payment_id: uuid.UUID) -> list[PaymentAttempt]:
        return list(
            self.db.scalars(
                select(PaymentAttempt)
                .where(PaymentAttempt.payment_id == payment_id)
                .order_by(PaymentAttempt.attempt_number)
            )
        )

    def next_attempt_number(self, payment_id: uuid.UUID) -> int:
        current = (
            self.db.scalar(
                select(func.max(PaymentAttempt.attempt_number)).where(
                    PaymentAttempt.payment_id == payment_id
                )
            )
            or 0
        )
        return current + 1


class PaymentWebhookRepository(BaseRepository[PaymentWebhook]):
    model = PaymentWebhook

    def get_by_provider_event(self, provider, event_id: str) -> PaymentWebhook | None:
        return self.db.scalars(
            select(PaymentWebhook).where(
                PaymentWebhook.provider == provider, PaymentWebhook.event_id == event_id
            )
        ).first()


class TransactionRepository(BaseRepository[Transaction]):
    model = Transaction

    def list_by_order(self, order_id: uuid.UUID) -> list[Transaction]:
        return list(
            self.db.scalars(
                select(Transaction)
                .where(Transaction.order_id == order_id)
                .order_by(Transaction.created_at)
            )
        )

    def sum_by_user_and_type(
        self,
        user_id: uuid.UUID,
        *,
        type: TransactionType,
        since: datetime | None = None,
    ) -> Decimal:
        """Driver earnings (Phase 8 spec §38) — sums DRIVER_PAYOUT rows for
        this user, optionally windowed to `since` (today/week/month)."""
        stmt = select(func.coalesce(func.sum(Transaction.amount), 0)).where(
            Transaction.user_id == user_id, Transaction.type == type
        )
        if since is not None:
            stmt = stmt.where(Transaction.created_at >= since)
        return self.db.scalar(stmt) or Decimal("0")

    def balance_for_user(self, user_id: uuid.UUID) -> Decimal:
        """Net credited balance for a farmer/driver — the sum of payout rows
        made out to them. There's no withdrawal/payout-out transaction type
        yet (real bank payout is future-phase scope, docs/business-logic.md
        §6), so this is just gross payouts received to date."""
        stmt = select(func.coalesce(func.sum(Transaction.amount), 0)).where(
            Transaction.user_id == user_id,
            Transaction.type.in_([TransactionType.FARMER_PAYOUT, TransactionType.DRIVER_PAYOUT]),
        )
        return self.db.scalar(stmt) or Decimal("0")
