"""Top-level `/checkout` (Phase 12 spec §27, §56) — a thin alias over the
same `CheckoutService`/`PaymentService` the existing `/buyer/checkout` +
`/buyer/order-groups/{id}/pay` endpoints already use (Phase 7/10), so there
is exactly one implementation of the actual business logic. `POST /checkout`
creates the OrderGroup (the "session" the spec describes — see
docs/business-logic.md for why this project doesn't also add a separate
`checkout_sessions` table: an OrderGroup sitting in PENDING *is* the pending
checkout). `POST /checkout/{id}/confirm` is "pay for everything in this
group," i.e. spec §22/§68's "bitta umumiy payment"."""

import uuid

import redis
from fastapi import APIRouter, Depends, Header
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.dependencies import require_active_buyer
from app.core.exceptions import OrderGroupNotFoundError, PaymentRateLimitError
from app.core.redis import get_redis
from app.models.buyer import BuyerProfile
from app.schemas.checkout import CheckoutRequest
from app.schemas.order import OrderGroupRead
from app.schemas.payment import PaymentRead
from app.services.checkout_service import CheckoutService
from app.services.order_service import OrderService
from app.services.payment_service import PaymentService
from app.services.rate_limit_service import RateLimitService

router = APIRouter(prefix="/checkout", tags=["checkout"])


def get_checkout_service(db: Session = Depends(get_db)) -> CheckoutService:
    return CheckoutService(db)


def get_order_service(db: Session = Depends(get_db)) -> OrderService:
    return OrderService(db)


def get_payment_service(db: Session = Depends(get_db)) -> PaymentService:
    return PaymentService(db)


@router.post(
    "",
    response_model=OrderGroupRead,
    status_code=201,
    summary="Checkout the current cart",
    description="Identical to POST /buyer/checkout — kept at this path too to match spec §56.",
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
def create_checkout(
    payload: CheckoutRequest,
    idempotency_key: str | None = Header(None, alias="Idempotency-Key"),
    buyer: BuyerProfile = Depends(require_active_buyer),
    checkout_service: CheckoutService = Depends(get_checkout_service),
    order_service: OrderService = Depends(get_order_service),
) -> OrderGroupRead:
    order_group = checkout_service.checkout(buyer, payload, idempotency_key)
    return order_service.get_buyer_order_group(buyer, order_group.id)


@router.get(
    "/{checkout_id}",
    response_model=OrderGroupRead,
    summary="Checkout status — the order group it created",
    responses={404: {"description": "ORDER_GROUP_NOT_FOUND"}},
)
def get_checkout(
    checkout_id: uuid.UUID,
    buyer: BuyerProfile = Depends(require_active_buyer),
    order_service: OrderService = Depends(get_order_service),
) -> OrderGroupRead:
    return order_service.get_buyer_order_group(buyer, checkout_id)


@router.post(
    "/{checkout_id}/confirm",
    response_model=list[PaymentRead],
    status_code=201,
    summary="Confirm & pay for the whole checkout in one action (spec §22, §68)",
    responses={
        403: {"description": "FORBIDDEN or BUYER_SUSPENDED"},
        404: {"description": "ORDER_GROUP_NOT_FOUND"},
        429: {"description": "PAYMENT_RATE_LIMIT"},
    },
)
def confirm_checkout(
    checkout_id: uuid.UUID,
    idempotency_key: str | None = Header(None, alias="Idempotency-Key"),
    test_scenario: str | None = None,
    buyer: BuyerProfile = Depends(require_active_buyer),
    order_service: OrderService = Depends(get_order_service),
    payment_service: PaymentService = Depends(get_payment_service),
    redis_client: redis.Redis = Depends(get_redis),
) -> list[PaymentRead]:
    settings = get_settings()
    if not RateLimitService(redis_client).hit(
        f"payment_rl:{buyer.id}", limit=settings.payment_rate_limit_per_minute, window_seconds=60
    ):
        raise PaymentRateLimitError("Too many payment attempts — try again shortly")

    group = order_service.order_groups.get_owned(checkout_id, buyer.id)
    if group is None:
        raise OrderGroupNotFoundError("Order group not found")

    payments = payment_service.pay_group(
        group.orders, idempotency_key=idempotency_key, test_scenario=test_scenario
    )
    return [PaymentRead.model_validate(p) for p in payments]
