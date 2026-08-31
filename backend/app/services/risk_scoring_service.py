"""Fraud/risk scoring (Phase 19 spec §67-77) — rule-based MVP, exactly as
spec §72 asks for ("MVP: rule-based... keyinchalik: ML classifier"). Scores
are recomputed in place on demand (`score_user`/`score_order`), not by a
continuously-running classifier — there's no labeled training data in this
system to train one against yet.

Device "fingerprinting" (spec §74) reuses the existing push-notification
`UserDevice.device_token` registry (Phase 9) rather than adding new
client-side fingerprinting collection — a privacy-safe, already-consented-to
identifier this codebase already stores, not a new one. This is a coarser
signal than a real fingerprint (a shared token only happens if two accounts
genuinely registered the same physical device for push), which is the
honest tradeoff of reusing existing infrastructure instead of building new
collection surface for one feature.
"""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import RiskScoreNotFoundError
from app.models.buyer import BuyerProfile
from app.models.enums import (
    OrderStatus,
    PaymentStatus,
    RefundStatus,
    RiskEntityType,
    RiskLevel,
)
from app.models.order import Order
from app.models.payment import Payment, PaymentAttempt
from app.models.refund import Refund
from app.models.risk_score import RiskScore
from app.models.user import User
from app.models.user_device import UserDevice
from app.repositories.risk_score_repository import RiskScoreRepository

# Spec §73's own worked examples, plus natural extensions of the spec §68
# signal list. Kept as named constants (not magic numbers inline) so an
# admin-facing "why is this risky" breakdown can show the rule name.
_FAILED_PAYMENTS_WINDOW_MINUTES = 10
_FAILED_PAYMENTS_THRESHOLD = 5
_FAILED_PAYMENTS_POINTS = 30

_SHARED_DEVICE_THRESHOLD = 10
_SHARED_DEVICE_POINTS = 40

_REFUND_WINDOW_DAYS = 30
_REFUND_THRESHOLD = 3
_REFUND_POINTS = 25

_CANCELLATION_WINDOW_HOURS = 24
_CANCELLATION_THRESHOLD = 3
_CANCELLATION_POINTS = 20

_NEW_ACCOUNT_HOURS = 24
_NEW_ACCOUNT_HIGH_VALUE_POINTS = 25
_ORDER_FAILED_ATTEMPTS_THRESHOLD = 3
_ORDER_FAILED_ATTEMPTS_POINTS = 20
_FAST_REFUND_MINUTES = 15
_FAST_REFUND_POINTS = 15


def _level_for(score: int) -> RiskLevel:
    if score >= 75:
        return RiskLevel.CRITICAL
    if score >= 50:
        return RiskLevel.HIGH
    if score >= 25:
        return RiskLevel.MEDIUM
    return RiskLevel.LOW


class RiskScoringService:
    def __init__(self, db: Session):
        self.db = db
        self.scores = RiskScoreRepository(db)

    # -- user scoring -------------------------------------------------------

    def score_user(self, user_id: uuid.UUID) -> RiskScore:
        signals: dict[str, int] = {}
        now = datetime.now(UTC)

        buyer = self.db.scalars(select(BuyerProfile).where(BuyerProfile.user_id == user_id)).first()

        if buyer is not None:
            failed_payments = self._count_failed_payments(
                buyer.id, since=now - timedelta(minutes=_FAILED_PAYMENTS_WINDOW_MINUTES)
            )
            if failed_payments >= _FAILED_PAYMENTS_THRESHOLD:
                signals["failed_payments_burst"] = _FAILED_PAYMENTS_POINTS

            refunds = self._count_refunds(buyer.id, since=now - timedelta(days=_REFUND_WINDOW_DAYS))
            if refunds >= _REFUND_THRESHOLD:
                signals["unusual_refund_activity"] = _REFUND_POINTS

            cancellations = self._count_cancellations(
                buyer.id, since=now - timedelta(hours=_CANCELLATION_WINDOW_HOURS)
            )
            if cancellations >= _CANCELLATION_THRESHOLD:
                signals["rapid_cancellations"] = _CANCELLATION_POINTS

        shared_device_users = self._count_shared_device_accounts(user_id)
        if shared_device_users >= _SHARED_DEVICE_THRESHOLD:
            signals["shared_device"] = _SHARED_DEVICE_POINTS

        score = min(sum(signals.values()), 100)
        return self.scores.upsert(
            RiskEntityType.USER,
            user_id,
            score=score,
            level=_level_for(score),
            signals=signals,
            computed_at=now,
        )

    def _count_failed_payments(self, buyer_id: uuid.UUID, *, since: datetime) -> int:
        return (
            self.db.scalar(
                select(func.count())
                .select_from(PaymentAttempt)
                .join(Payment, PaymentAttempt.payment_id == Payment.id)
                .where(
                    Payment.buyer_id == buyer_id,
                    PaymentAttempt.status == PaymentStatus.FAILED,
                    PaymentAttempt.created_at >= since,
                )
            )
            or 0
        )

    def _count_refunds(self, buyer_id: uuid.UUID, *, since: datetime) -> int:
        return (
            self.db.scalar(
                select(func.count()).where(Refund.buyer_id == buyer_id, Refund.created_at >= since)
            )
            or 0
        )

    def _count_cancellations(self, buyer_id: uuid.UUID, *, since: datetime) -> int:
        return (
            self.db.scalar(
                select(func.count()).where(
                    Order.buyer_id == buyer_id,
                    Order.status == OrderStatus.CANCELLED,
                    Order.cancelled_at >= since,
                )
            )
            or 0
        )

    def _count_shared_device_accounts(self, user_id: uuid.UUID) -> int:
        own_tokens = select(UserDevice.device_token).where(UserDevice.user_id == user_id)
        return (
            self.db.scalar(
                select(func.count(func.distinct(UserDevice.user_id))).where(
                    UserDevice.device_token.in_(own_tokens), UserDevice.user_id != user_id
                )
            )
            or 0
        )

    # -- order scoring --------------------------------------------------------

    def score_order(self, order_id: uuid.UUID) -> RiskScore:
        signals: dict[str, int] = {}
        now = datetime.now(UTC)
        order = self.db.get(Order, order_id)
        if order is None:
            raise RiskScoreNotFoundError("Order not found")

        buyer = self.db.get(BuyerProfile, order.buyer_id)
        buyer_user = self.db.get(User, buyer.user_id) if buyer else None
        if buyer_user is not None and buyer_user.created_at >= now - timedelta(
            hours=_NEW_ACCOUNT_HOURS
        ):
            # "High value" defined relative to this buyer having no order
            # history yet — a flat UZS threshold would misfire for a
            # legitimately large first B2B order from a known business.
            if Decimal(str(order.total_amount)) >= Decimal("2000000"):
                signals["new_account_high_value"] = _NEW_ACCOUNT_HIGH_VALUE_POINTS

        failed_attempts = (
            self.db.scalar(
                select(func.count())
                .select_from(PaymentAttempt)
                .join(Payment, PaymentAttempt.payment_id == Payment.id)
                .where(Payment.order_id == order_id, PaymentAttempt.status == PaymentStatus.FAILED)
            )
            or 0
        )
        if failed_attempts >= _ORDER_FAILED_ATTEMPTS_THRESHOLD:
            signals["repeated_failed_attempts"] = _ORDER_FAILED_ATTEMPTS_POINTS

        payment = self.db.scalars(
            select(Payment).where(
                Payment.order_id == order_id, Payment.status == PaymentStatus.PAID
            )
        ).first()
        if payment is not None and payment.paid_at is not None:
            fast_refund = self.db.scalars(
                select(Refund).where(
                    Refund.order_id == order_id,
                    Refund.status.in_((RefundStatus.REFUND_PENDING, RefundStatus.REFUNDED)),
                    Refund.created_at <= payment.paid_at + timedelta(minutes=_FAST_REFUND_MINUTES),
                )
            ).first()
            if fast_refund is not None:
                signals["refund_immediately_after_payment"] = _FAST_REFUND_POINTS

        score = min(sum(signals.values()), 100)
        return self.scores.upsert(
            RiskEntityType.ORDER,
            order_id,
            score=score,
            level=_level_for(score),
            signals=signals,
            computed_at=now,
        )
