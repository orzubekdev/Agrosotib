"""Cart -> Order Group checkout (Phase 7 spec §4-14)."""

from fastapi import APIRouter, Depends, Header
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_active_buyer
from app.models.buyer import BuyerProfile
from app.schemas.checkout import CheckoutRequest
from app.schemas.order import OrderGroupRead
from app.services.checkout_service import CheckoutService
from app.services.order_service import OrderService

router = APIRouter(prefix="/buyer/checkout", tags=["checkout"])


def get_checkout_service(db: Session = Depends(get_db)) -> CheckoutService:
    return CheckoutService(db)


def get_order_service(db: Session = Depends(get_db)) -> OrderService:
    return OrderService(db)


@router.post(
    "",
    response_model=OrderGroupRead,
    status_code=201,
    summary="Checkout the current cart",
    description=(
        "Splits the cart into one Order per farmer inside an OrderGroup. Validates the whole "
        "cart first (product/farmer state, quantity bounds, price, delivery/pickup support) — "
        "any failure creates nothing. Send `Idempotency-Key` to make a retried request safe: "
        "the same key returns the OrderGroup created by the first successful call."
    ),
    responses={
        400: {
            "description": (
                "CART_EMPTY, PRODUCT_INACTIVE, QUANTITY_TOO_LOW/HIGH, INVALID_QUANTITY, "
                "DELIVERY_ADDRESS_REQUIRED, DELIVERY_METHOD_NOT_SUPPORTED, FARMER_ADDRESS_NOT_FOUND"
            )
        },
        403: {"description": "BUYER_SUSPENDED, FARMER_NOT_APPROVED, or FARMER_SUSPENDED"},
        404: {"description": "ADDRESS_NOT_FOUND"},
        409: {"description": "PRICE_CHANGED"},
    },
)
def checkout(
    payload: CheckoutRequest,
    idempotency_key: str | None = Header(None, alias="Idempotency-Key"),
    buyer: BuyerProfile = Depends(require_active_buyer),
    checkout_service: CheckoutService = Depends(get_checkout_service),
    order_service: OrderService = Depends(get_order_service),
) -> OrderGroupRead:
    order_group = checkout_service.checkout(buyer, payload, idempotency_key)
    return order_service.get_buyer_order_group(buyer, order_group.id)
