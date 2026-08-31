import uuid
from datetime import datetime

from pydantic import BaseModel

from app.models.enums import LedgerEntryStatus, LedgerTransactionType
from app.schemas.base import ORMBase


class FinancialTransactionRead(ORMBase):
    id: uuid.UUID
    transaction_number: str
    type: LedgerTransactionType
    reference_type: str
    reference_id: uuid.UUID
    from_account: str
    to_account: str
    amount: float
    currency: str
    status: LedgerEntryStatus
    created_at: datetime


class AdminFinanceDashboardRead(BaseModel):
    """Phase 10 spec §44-46, extended Phase 18 spec §93 (pending_escrow,
    commission_total, net_revenue)."""

    gmv: float
    platform_revenue: float
    farmer_earnings: float
    driver_earnings: float
    pending_payouts: float
    completed_payouts: float
    total_refunds: float
    failed_payments: int
    # Phase 18 additions:
    pending_escrow: float
    commission_total: float
    net_revenue: float
