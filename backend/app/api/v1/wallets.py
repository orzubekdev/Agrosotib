"""Farmer/driver wallet balance + admin wallet list (Phase 10 spec §22-24,
§37, §43)."""

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import (
    get_current_driver_profile,
    require_active_buyer,
    require_approved_seller,
    require_driver_logistics_enabled,
    require_permission,
)
from app.core.exceptions import WalletNotFoundError
from app.models.buyer import BuyerProfile
from app.models.driver import DriverProfile
from app.models.enums import WalletOwnerType
from app.models.farmer import SellerProfile
from app.models.user import User
from app.models.wallet import Wallet
from app.repositories.wallet_repository import WalletRepository
from app.schemas.pagination import Page
from app.schemas.wallet import WalletRead
from app.services.wallet_service import WalletService

router = APIRouter(tags=["wallets"])
admin_router = APIRouter(prefix="/admin/wallets", tags=["admin"])

_require_read = require_permission("wallets.read")


def get_wallet_service(db: Session = Depends(get_db)) -> WalletService:
    return WalletService(db)


@router.get("/farmer/wallet", response_model=WalletRead, summary="My wallet balance")
def get_farmer_wallet(
    farmer: SellerProfile = Depends(require_approved_seller),
    service: WalletService = Depends(get_wallet_service),
) -> WalletRead:
    return WalletRead.model_validate(service.get_or_create(WalletOwnerType.FARMER, farmer.id))


@router.get(
    "/driver/wallet",
    response_model=WalletRead,
    summary="My wallet balance",
    dependencies=[Depends(require_driver_logistics_enabled)],
)
def get_driver_wallet(
    driver: DriverProfile = Depends(get_current_driver_profile),
    service: WalletService = Depends(get_wallet_service),
) -> WalletRead:
    return WalletRead.model_validate(service.get_or_create(WalletOwnerType.DRIVER, driver.id))


@router.get("/buyer/wallet", response_model=WalletRead, summary="My wallet balance")
def get_buyer_wallet(
    buyer: BuyerProfile = Depends(require_active_buyer),
    service: WalletService = Depends(get_wallet_service),
) -> WalletRead:
    """Phase 18 spec §22 widens wallets to buyers too — nothing in this
    codebase credits a buyer wallet yet (refunds go straight back to the
    original payment method, not store credit), so this always reads a
    freshly-created zero-balance wallet today. Still real, queryable
    infrastructure: a future store-credit feature has a wallet to land in
    without a schema change."""
    return WalletRead.model_validate(service.get_or_create(WalletOwnerType.BUYER, buyer.id))


@admin_router.get("", response_model=Page[WalletRead], summary="All wallets")
def admin_list_wallets(
    owner_type: WalletOwnerType | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: User = Depends(_require_read),
    db: Session = Depends(get_db),
) -> Page[WalletRead]:
    base = select(Wallet)
    if owner_type is not None:
        base = base.where(Wallet.owner_type == owner_type)
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    items = list(
        db.scalars(
            base.order_by(Wallet.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
        )
    )
    return Page.of(
        [WalletRead.model_validate(w) for w in items], page=page, page_size=page_size, total=total
    )


@admin_router.get("/{wallet_id}", response_model=WalletRead, summary="Wallet detail (admin)")
def admin_get_wallet(
    wallet_id: uuid.UUID,
    user: User = Depends(_require_read),
    db: Session = Depends(get_db),
) -> WalletRead:
    wallet = WalletRepository(db).get(wallet_id)
    if wallet is None:
        raise WalletNotFoundError("Wallet not found")
    return WalletRead.model_validate(wallet)
