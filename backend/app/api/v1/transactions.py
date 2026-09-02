"""Farmer/driver own financial history + admin, unrestricted (Phase 10 spec
§42-43). A user only ever sees ledger rows naming their own account —
`account_for(...)` is always derived from the authenticated profile, never
accepted from the client."""

from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import (
    get_current_driver_profile,
    require_approved_seller,
    require_permission,
)
from app.models.driver import DriverProfile
from app.models.enums import LedgerTransactionType
from app.models.farmer import SellerProfile
from app.models.user import User
from app.repositories.ledger_repository import FinancialTransactionRepository
from app.schemas.ledger import FinancialTransactionRead
from app.schemas.pagination import Page
from app.services.ledger_service import account_for

router = APIRouter(tags=["transactions"])
admin_router = APIRouter(prefix="/admin/transactions", tags=["admin"])

_require_read = require_permission("transactions.read")


@router.get(
    "/farmer/transactions",
    response_model=Page[FinancialTransactionRead],
    summary="My ledger history",
)
def list_farmer_transactions(
    type: LedgerTransactionType | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    farmer: SellerProfile = Depends(require_approved_seller),
    db: Session = Depends(get_db),
) -> Page[FinancialTransactionRead]:
    items, total = FinancialTransactionRepository(db).list_for_account_paginated(
        account_for("FARMER", farmer.id),
        type=type,
        date_from=date_from,
        date_to=date_to,
        page=page,
        page_size=page_size,
    )
    return Page.of(
        [FinancialTransactionRead.model_validate(t) for t in items],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.get(
    "/driver/transactions",
    response_model=Page[FinancialTransactionRead],
    summary="My ledger history",
)
def list_driver_transactions(
    type: LedgerTransactionType | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    driver: DriverProfile = Depends(get_current_driver_profile),
    db: Session = Depends(get_db),
) -> Page[FinancialTransactionRead]:
    items, total = FinancialTransactionRepository(db).list_for_account_paginated(
        account_for("DRIVER", driver.id),
        type=type,
        date_from=date_from,
        date_to=date_to,
        page=page,
        page_size=page_size,
    )
    return Page.of(
        [FinancialTransactionRead.model_validate(t) for t in items],
        page=page,
        page_size=page_size,
        total=total,
    )


@admin_router.get("", response_model=Page[FinancialTransactionRead], summary="All ledger entries")
def admin_list_transactions(
    type: LedgerTransactionType | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: User = Depends(_require_read),
    db: Session = Depends(get_db),
) -> Page[FinancialTransactionRead]:
    items, total = FinancialTransactionRepository(db).list_paginated(
        type=type, date_from=date_from, date_to=date_to, page=page, page_size=page_size
    )
    return Page.of(
        [FinancialTransactionRead.model_validate(t) for t in items],
        page=page,
        page_size=page_size,
        total=total,
    )
