""""Notify me" back-in-stock subscriptions (Phase 12 spec §52-53)."""

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_active_buyer
from app.models.buyer import BuyerProfile
from app.schemas.base import MessageResponse
from app.schemas.stock_alert import StockAlertRead
from app.services.stock_alert_service import StockAlertService

product_router = APIRouter(prefix="/products", tags=["stock-alerts"])
buyer_router = APIRouter(prefix="/buyer/stock-alerts", tags=["stock-alerts"])


def get_stock_alert_service(db: Session = Depends(get_db)) -> StockAlertService:
    return StockAlertService(db)


@product_router.post(
    "/{product_id}/stock-alerts",
    response_model=StockAlertRead,
    status_code=201,
    summary="Notify me when this product is back in stock",
    responses={404: {"description": "PRODUCT_NOT_FOUND"}},
)
def subscribe(
    product_id: uuid.UUID,
    buyer: BuyerProfile = Depends(require_active_buyer),
    service: StockAlertService = Depends(get_stock_alert_service),
) -> StockAlertRead:
    return service.subscribe(buyer, product_id)


@product_router.delete(
    "/{product_id}/stock-alerts",
    response_model=MessageResponse,
    summary="Cancel a stock alert subscription",
    responses={404: {"description": "STOCK_ALERT_NOT_FOUND"}},
)
def unsubscribe(
    product_id: uuid.UUID,
    buyer: BuyerProfile = Depends(require_active_buyer),
    service: StockAlertService = Depends(get_stock_alert_service),
) -> MessageResponse:
    service.unsubscribe(buyer, product_id)
    return MessageResponse(message="Stock alert removed")


@buyer_router.get("", response_model=list[StockAlertRead], summary="My stock alert subscriptions")
def list_my_alerts(
    buyer: BuyerProfile = Depends(require_active_buyer),
    service: StockAlertService = Depends(get_stock_alert_service),
) -> list[StockAlertRead]:
    return service.list_for_buyer(buyer)
