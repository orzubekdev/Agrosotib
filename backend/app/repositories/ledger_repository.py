import uuid
from datetime import datetime

from sqlalchemy import func, select

from app.models.enums import LedgerTransactionType
from app.models.financial_audit_log import FinancialAuditLog
from app.models.ledger import FinancialTransaction
from app.repositories.base import BaseRepository


class FinancialTransactionRepository(BaseRepository[FinancialTransaction]):
    """No `update`/`delete` is ever called against this repository — the
    ledger is immutable (Phase 10 spec §21). `BaseRepository.create()` is
    the only write path this class relies on."""

    model = FinancialTransaction

    def list_by_reference(
        self, *, reference_type: str, reference_id: uuid.UUID
    ) -> list[FinancialTransaction]:
        return list(
            self.db.scalars(
                select(FinancialTransaction)
                .where(
                    FinancialTransaction.reference_type == reference_type,
                    FinancialTransaction.reference_id == reference_id,
                )
                .order_by(FinancialTransaction.created_at)
            )
        )

    def list_for_account_paginated(
        self,
        account: str,
        *,
        type: LedgerTransactionType | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[FinancialTransaction], int]:
        """Every row naming `account` on either side — a farmer/driver's own
        transaction history (spec §42) or an admin filter (spec §43)."""
        base = select(FinancialTransaction).where(
            (FinancialTransaction.from_account == account)
            | (FinancialTransaction.to_account == account)
        )
        if type is not None:
            base = base.where(FinancialTransaction.type == type)
        if date_from is not None:
            base = base.where(FinancialTransaction.created_at >= date_from)
        if date_to is not None:
            base = base.where(FinancialTransaction.created_at <= date_to)

        total = self.db.scalar(select(func.count()).select_from(base.subquery())) or 0
        items = list(
            self.db.scalars(
                base.order_by(FinancialTransaction.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return items, total

    def list_paginated(
        self,
        *,
        type: LedgerTransactionType | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[FinancialTransaction], int]:
        """Admin, unrestricted (spec §43)."""
        base = select(FinancialTransaction)
        if type is not None:
            base = base.where(FinancialTransaction.type == type)
        if date_from is not None:
            base = base.where(FinancialTransaction.created_at >= date_from)
        if date_to is not None:
            base = base.where(FinancialTransaction.created_at <= date_to)

        total = self.db.scalar(select(func.count()).select_from(base.subquery())) or 0
        items = list(
            self.db.scalars(
                base.order_by(FinancialTransaction.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return items, total

    def sum_by_type(
        self,
        type: LedgerTransactionType,
        *,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
    ) -> float:
        """GMV/revenue building block (spec §44-46) — sums every POSTED
        (non-reversed-away) row of one type in a window."""
        stmt = select(func.coalesce(func.sum(FinancialTransaction.amount), 0)).where(
            FinancialTransaction.type == type
        )
        if date_from is not None:
            stmt = stmt.where(FinancialTransaction.created_at >= date_from)
        if date_to is not None:
            stmt = stmt.where(FinancialTransaction.created_at <= date_to)
        return self.db.scalar(stmt) or 0

    def sum_by_type_and_leg(
        self,
        type: LedgerTransactionType,
        leg: str,
        *,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
    ) -> float:
        """Phase 11 spec §28's "Delivery Revenue" vs "Commission" split —
        `PaymentService._post_to_ledger`/`DeliveryService.complete` tag each
        `PLATFORM_COMMISSION` leg with `entry_metadata={"leg": ...}`
        ("product"/"buyer_service_fee" for the order side, "delivery" for
        the delivery side); this filters on that tag directly rather than
        needing a third ledger type."""
        stmt = select(func.coalesce(func.sum(FinancialTransaction.amount), 0)).where(
            FinancialTransaction.type == type,
            FinancialTransaction.entry_metadata["leg"].astext == leg,
        )
        if date_from is not None:
            stmt = stmt.where(FinancialTransaction.created_at >= date_from)
        if date_to is not None:
            stmt = stmt.where(FinancialTransaction.created_at <= date_to)
        return self.db.scalar(stmt) or 0


class FinancialAuditLogRepository(BaseRepository[FinancialAuditLog]):
    model = FinancialAuditLog

    def list_by_reference(
        self, *, reference_type: str, reference_id: uuid.UUID
    ) -> list[FinancialAuditLog]:
        return list(
            self.db.scalars(
                select(FinancialAuditLog)
                .where(
                    FinancialAuditLog.reference_type == reference_type,
                    FinancialAuditLog.reference_id == reference_id,
                )
                .order_by(FinancialAuditLog.created_at)
            )
        )
