"""Admin finance dashboard + reconciliation trigger (Phase 10 spec §44-48)."""

import uuid
from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_permission
from app.core.exceptions import PaymentNotFoundError
from app.models.user import User
from app.repositories.payment_repository import PaymentRepository
from app.schemas.ledger import AdminFinanceDashboardRead
from app.services.finance_dashboard_service import FinanceDashboardService
from app.services.payment_provider import MockPaymentProvider
from app.services.reconciliation_service import ReconciliationService

router = APIRouter(prefix="/admin/finance", tags=["admin"])

_require_reports = require_permission("reports.read")


@router.get("/dashboard", response_model=AdminFinanceDashboardRead, summary="Finance dashboard")
def finance_dashboard(
    date_from: date | None = None,
    date_to: date | None = None,
    user: User = Depends(_require_reports),
    db: Session = Depends(get_db),
) -> AdminFinanceDashboardRead:
    return FinanceDashboardService(db).dashboard(date_from=date_from, date_to=date_to)


@router.post(
    "/reconcile/{payment_id}",
    response_model=dict,
    summary="Reconcile one payment against the provider's own record",
    responses={404: {"description": "PAYMENT_NOT_FOUND"}},
)
def reconcile_payment(
    payment_id: uuid.UUID,
    user: User = Depends(_require_reports),
    db: Session = Depends(get_db),
) -> dict:
    payment = PaymentRepository(db).get(payment_id)
    if payment is None:
        raise PaymentNotFoundError("Payment not found")
    matches = ReconciliationService(db).reconcile_payment(payment, MockPaymentProvider())
    return {"payment_id": str(payment_id), "matches": matches}


@router.get(
    "/reconcile/order/{order_id}",
    response_model=dict,
    summary="Validate one order's ledger balances (debit == credit)",
)
def reconcile_order(
    order_id: uuid.UUID,
    user: User = Depends(_require_reports),
    db: Session = Depends(get_db),
) -> dict:
    ReconciliationService(db).check_order_balance(order_id)
    return {"order_id": str(order_id), "balanced": True}
