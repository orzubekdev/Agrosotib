"""Admin payment list + per-payment attempt history (Phase 10 spec §16-17,
§43). Buyer-facing pay/retry/get endpoints stay in `buyer_orders.py`
(Phase 7, unchanged paths)."""

import uuid
from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_permission
from app.core.exceptions import PaymentNotFoundError
from app.models.enums import PaymentStatus
from app.models.user import User
from app.repositories.payment_repository import PaymentAttemptRepository, PaymentRepository
from app.schemas.pagination import Page
from app.schemas.payment import PaymentAttemptRead, PaymentRead

admin_router = APIRouter(prefix="/admin/payments", tags=["admin"])

_require_read = require_permission("payments.read")


@admin_router.get("", response_model=Page[PaymentRead], summary="All payments")
def admin_list_payments(
    status: PaymentStatus | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: User = Depends(_require_read),
    db: Session = Depends(get_db),
) -> Page[PaymentRead]:
    items, total = PaymentRepository(db).list_paginated(
        status=status, date_from=date_from, date_to=date_to, page=page, page_size=page_size
    )
    return Page.of(
        [PaymentRead.model_validate(p) for p in items], page=page, page_size=page_size, total=total
    )


@admin_router.get(
    "/{payment_id}/attempts",
    response_model=list[PaymentAttemptRead],
    summary="One payment's attempt history",
    responses={404: {"description": "PAYMENT_NOT_FOUND"}},
)
def admin_list_payment_attempts(
    payment_id: uuid.UUID,
    user: User = Depends(_require_read),
    db: Session = Depends(get_db),
) -> list[PaymentAttemptRead]:
    if PaymentRepository(db).get(payment_id) is None:
        raise PaymentNotFoundError("Payment not found")
    attempts = PaymentAttemptRepository(db).list_by_payment(payment_id)
    return [PaymentAttemptRead.model_validate(a) for a in attempts]
