"""Farmer/driver withdrawal requests (Phase 10 spec §37-41). MVP has no real
bank rail — a request just sits `PENDING` until an admin marks it
`COMPLETED`/`FAILED` (spec §70 DON'T DO: no real bank payout integration
this phase); the wallet debit happens immediately at request time so the
money can't be double-spent by a second payout request in the meantime.
"""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import (
    InvalidPayoutAmountError,
    PayoutAmountTooHighError,
    PayoutAmountTooLowError,
    PayoutNotFoundError,
    PayoutNotRetryableError,
    PayoutRetryLimitExceededError,
)
from app.models.enums import (
    LedgerTransactionType,
    NotificationType,
    PayoutStatus,
    WalletOwnerType,
)
from app.models.financial_audit_log import FinancialAuditLog
from app.models.payout import Payout
from app.repositories.ledger_repository import FinancialAuditLogRepository
from app.repositories.payout_repository import PayoutRepository
from app.services.event_service import EventService
from app.services.ledger_service import LedgerService, account_for
from app.services.notification_service import NotificationService
from app.services.wallet_service import WalletService


class PayoutService:
    def __init__(self, db: Session):
        self.db = db
        self.settings = get_settings()
        self.payouts = PayoutRepository(db)
        self.wallets = WalletService(db)
        self.ledger = LedgerService(db)
        self.notifications = NotificationService(db)
        self.audit = FinancialAuditLogRepository(db)
        self.events = EventService(db)

    def _audit(
        self,
        action: str,
        payout_id: uuid.UUID,
        *,
        performed_by: uuid.UUID | None,
        amount: Decimal | None = None,
    ) -> None:
        self.audit.create(
            FinancialAuditLog(
                action=action,
                reference_type="payout",
                reference_id=payout_id,
                performed_by_user_id=performed_by,
                amount=amount,
                currency="UZS",
            )
        )

    def request(
        self,
        owner_type: WalletOwnerType,
        owner_id: uuid.UUID,
        *,
        user_id: uuid.UUID,
        amount: Decimal,
        destination: str,
    ) -> Payout:
        if amount <= 0:
            raise InvalidPayoutAmountError("Payout amount must be positive")
        if amount < Decimal(str(self.settings.min_payout_amount)):
            raise PayoutAmountTooLowError(
                f"Minimum payout amount is {self.settings.min_payout_amount}"
            )
        # 0 means unlimited (spec §41's MAX_PAYOUT_AMOUNT, default off).
        if self.settings.max_payout_amount and amount > Decimal(
            str(self.settings.max_payout_amount)
        ):
            raise PayoutAmountTooHighError(
                f"Maximum payout amount is {self.settings.max_payout_amount}"
            )

        wallet = self.wallets.get_or_create(owner_type, owner_id)
        payout = Payout(
            owner_type=owner_type,
            owner_id=owner_id,
            wallet_id=wallet.id,
            amount=amount,
            destination=destination,
            status=PayoutStatus.PENDING,
        )
        self.payouts.create(payout)

        # Debited immediately (spec §26 concurrency: the row lock inside
        # debit_available makes this safe against a second concurrent
        # request over-spending the same balance) — raises
        # InsufficientBalanceError if the balance won't cover it.
        self.wallets.debit_available(
            owner_type,
            owner_id,
            amount,
            description=f"Payout request {payout.id}",
        )
        entry = self.ledger.record(
            type=LedgerTransactionType.PAYOUT,
            reference_type="payout",
            reference_id=payout.id,
            from_account=account_for(owner_type.value, owner_id),
            to_account=account_for("PLATFORM"),
            amount=amount,
        )
        self._audit("PAYOUT_REQUESTED", payout.id, performed_by=user_id, amount=amount)
        self.notifications.create(
            user_id,
            NotificationType.PAYOUT_CREATED,
            "Pul yechish so'rovi yuborildi",
            f"{amount} {payout.currency} miqdorida pul yechish so'rovi qabul qilindi",
            data={"payout_id": str(payout.id), "ledger_entry_id": str(entry.id)},
        )
        self.events.emit_user_event(
            event_type="PAYOUT_CREATED",
            user_id=user_id,
            payload={"payout_id": str(payout.id)},
            durable=False,
        )
        self.db.commit()
        return payout

    def admin_retry(
        self, admin_user_id: uuid.UUID, payout_id: uuid.UUID, *, user_id: uuid.UUID
    ) -> Payout:
        """Re-attempts a FAILED payout in place (spec §41, §133-136) — same
        row, `retry_count` bumped, re-debits the wallet and re-posts to
        PENDING exactly like a fresh `request()` would, capped at
        `payout_max_retries` so a permanently-broken destination doesn't
        retry forever. Failed's earlier `admin_fail` already refunded the
        original debit back to the wallet, so this debits it again."""
        payout = self._get(payout_id)
        if payout.status != PayoutStatus.FAILED:
            raise PayoutNotRetryableError(f"Payout is {payout.status}, not FAILED")
        if payout.retry_count >= self.settings.payout_max_retries:
            raise PayoutRetryLimitExceededError(
                f"Payout already retried {payout.retry_count} times (max "
                f"{self.settings.payout_max_retries})"
            )

        amount = Decimal(str(payout.amount))
        self.wallets.debit_available(
            payout.owner_type,
            payout.owner_id,
            amount,
            description=f"Payout retry {payout.id}",
        )
        self.ledger.record(
            type=LedgerTransactionType.PAYOUT,
            reference_type="payout",
            reference_id=payout.id,
            from_account=account_for(payout.owner_type.value, payout.owner_id),
            to_account=account_for("PLATFORM"),
            amount=amount,
            metadata={"retry": True},
        )
        payout.status = PayoutStatus.PENDING
        payout.retry_count += 1
        payout.failed_reason = None
        payout.processed_at = None
        payout.processed_by_admin_id = None
        self._audit("PAYOUT_RETRIED", payout.id, performed_by=admin_user_id, amount=amount)
        self.notifications.create(
            user_id,
            NotificationType.PAYOUT_CREATED,
            "Pul yechish qayta urinilmoqda",
            f"{amount} {payout.currency} miqdorida pul yechish so'rovi qayta yuborildi",
        )
        self.db.commit()
        return payout

    def _get(self, payout_id: uuid.UUID) -> Payout:
        payout = self.payouts.get(payout_id)
        if payout is None:
            raise PayoutNotFoundError("Payout not found")
        return payout

    def admin_complete(
        self, admin_user_id: uuid.UUID, payout_id: uuid.UUID, *, user_id: uuid.UUID
    ) -> Payout:
        payout = self._get(payout_id)
        if payout.status not in (PayoutStatus.PENDING, PayoutStatus.PROCESSING):
            raise InvalidPayoutAmountError(f"Payout is {payout.status}, cannot complete")

        payout.status = PayoutStatus.COMPLETED
        payout.processed_at = datetime.now(UTC)
        payout.processed_by_admin_id = admin_user_id
        self._audit("PAYOUT_COMPLETED", payout.id, performed_by=admin_user_id, amount=payout.amount)
        self.notifications.create(
            user_id,
            NotificationType.PAYOUT_COMPLETED,
            "Pul yechish yakunlandi",
            f"{payout.amount} {payout.currency} hisobingizga o'tkazildi",
        )
        self.events.emit_user_event(
            event_type="PAYOUT_COMPLETED",
            user_id=user_id,
            payload={"payout_id": str(payout.id)},
            durable=False,
        )
        self.db.commit()
        return payout

    def admin_fail(
        self,
        admin_user_id: uuid.UUID,
        payout_id: uuid.UUID,
        *,
        user_id: uuid.UUID,
        reason: str,
    ) -> Payout:
        payout = self._get(payout_id)
        if payout.status not in (PayoutStatus.PENDING, PayoutStatus.PROCESSING):
            raise InvalidPayoutAmountError(f"Payout is {payout.status}, cannot fail")

        payout.status = PayoutStatus.FAILED
        payout.failed_reason = reason
        payout.processed_at = datetime.now(UTC)
        payout.processed_by_admin_id = admin_user_id

        # The debit at request time was provisional — give the money back.
        self.wallets.credit_available(
            payout.owner_type,
            payout.owner_id,
            Decimal(str(payout.amount)),
            description=f"Payout {payout.id} failed — refunded to wallet",
        )
        self.ledger.record(
            type=LedgerTransactionType.PAYOUT,
            reference_type="payout",
            reference_id=payout.id,
            from_account=account_for("PLATFORM"),
            to_account=account_for(payout.owner_type.value, payout.owner_id),
            amount=Decimal(str(payout.amount)),
            metadata={"reversal_reason": reason},
        )
        self._audit("PAYOUT_FAILED", payout.id, performed_by=admin_user_id, amount=payout.amount)
        self.notifications.create(
            user_id,
            NotificationType.PAYOUT_FAILED,
            "Pul yechish amalga oshmadi",
            f"{payout.amount} {payout.currency} so'rovi muvaffaqiyatsiz tugadi: {reason}",
        )
        self.events.emit_user_event(
            event_type="PAYOUT_FAILED",
            user_id=user_id,
            payload={"payout_id": str(payout.id)},
            durable=False,
        )
        self.db.commit()
        return payout
