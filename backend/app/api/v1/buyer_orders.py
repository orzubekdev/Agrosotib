"""Buyer order/order-group history + cancellation + payment (Phase 7
spec §15, §22-28)."""

import uuid
from datetime import date

import redis
from fastapi import APIRouter, Depends, Header, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.dependencies import (
    require_active_buyer,
    require_buyer,
    require_driver_logistics_enabled,
)
from app.core.exceptions import OrderGroupNotFoundError, PaymentRateLimitError
from app.core.redis import get_redis
from app.models.buyer import BuyerProfile
from app.models.enums import OrderGroupStatus, OrderStatus
from app.repositories.vehicle_repository import VehicleRepository
from app.schemas.delivery import BuyerDriverLocationRead, DeliveryRequestRead
from app.schemas.order import (
    BuyerOrderListItem,
    BuyerOrderRead,
    OrderCancelRequest,
    OrderGroupRead,
)
from app.schemas.pagination import Page
from app.schemas.payment import PaymentRead
from app.services.delivery_service import DeliveryService
from app.services.location_service import LocationService
from app.services.order_service import OrderService
from app.services.payment_service import PaymentService
from app.services.rate_limit_service import RateLimitService
from app.services.routing_service import RoutePoint, SimpleRoutingProvider


class PayOrderRequest(BaseModel):
    """`test_scenario` (Phase 10 spec §66) only ever matters with the mock
    provider — `TEST_SUCCESS`/`TEST_FAILED`/`TEST_PENDING`. A real provider
    integration would ignore it."""

    test_scenario: str | None = None


router = APIRouter(prefix="/buyer/orders", tags=["buyer-orders"])
group_router = APIRouter(prefix="/buyer/order-groups", tags=["buyer-orders"])


def get_order_service(db: Session = Depends(get_db)) -> OrderService:
    return OrderService(db)


def get_payment_service(db: Session = Depends(get_db)) -> PaymentService:
    return PaymentService(db)


def get_delivery_service(db: Session = Depends(get_db)) -> DeliveryService:
    return DeliveryService(db)


def get_location_service(
    db: Session = Depends(get_db), redis_client: redis.Redis = Depends(get_redis)
) -> LocationService:
    return LocationService(db, redis_client)


@router.get("", response_model=Page[BuyerOrderListItem], summary="List my orders")
def list_orders(
    status: OrderStatus | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    farmer_id: uuid.UUID | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    buyer: BuyerProfile = Depends(require_buyer),
    service: OrderService = Depends(get_order_service),
) -> Page[BuyerOrderListItem]:
    return service.list_buyer_orders(
        buyer,
        status=status,
        date_from=date_from,
        date_to=date_to,
        farmer_id=farmer_id,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/{order_id}",
    response_model=BuyerOrderRead,
    summary="Order detail",
    responses={404: {"description": "ORDER_NOT_FOUND"}},
)
def get_order(
    order_id: uuid.UUID,
    buyer: BuyerProfile = Depends(require_buyer),
    service: OrderService = Depends(get_order_service),
) -> BuyerOrderRead:
    return service.get_buyer_order(buyer, order_id)


@router.get(
    "/{order_id}/driver-location",
    response_model=BuyerDriverLocationRead | None,
    summary="Live driver location for an active delivery",
    description=(
        "Only returns data while a driver is assigned and the delivery is still in progress "
        "(spec §46) — null once delivered/cancelled, so there's nothing left to poll."
    ),
    responses={404: {"description": "ORDER_NOT_FOUND or DRIVER_LOGISTICS_DISABLED"}},
    dependencies=[Depends(require_driver_logistics_enabled)],
)
def get_driver_location(
    order_id: uuid.UUID,
    buyer: BuyerProfile = Depends(require_buyer),
    order_service: OrderService = Depends(get_order_service),
    delivery_service: DeliveryService = Depends(get_delivery_service),
    location_service: LocationService = Depends(get_location_service),
) -> BuyerDriverLocationRead | None:
    order = order_service.get_owned_buyer_order(buyer, order_id)
    assignment = delivery_service.get_active_assignment_for_order(order.id)
    if assignment is None:
        return None

    driver = assignment.driver
    vehicles = VehicleRepository(order_service.db).list_by_driver(driver.id)
    vehicle = next((v for v in vehicles if v.is_active), vehicles[0] if vehicles else None)
    cached = location_service.get_cached_location(driver.id)

    eta_minutes = None
    if cached is not None and order.delivery_address is not None:
        routing = SimpleRoutingProvider()
        eta_minutes = routing.calculate_eta(
            routing.calculate_distance(
                RoutePoint(cached.latitude, cached.longitude),
                RoutePoint(
                    float(order.delivery_address.latitude), float(order.delivery_address.longitude)
                ),
            )
        )

    return BuyerDriverLocationRead(
        driver_full_name=driver.user.full_name,
        driver_rating=float(driver.rating),
        vehicle_type=vehicle.vehicle_type if vehicle else None,
        vehicle_plate_number=vehicle.plate_number if vehicle else "",
        latitude=cached.latitude if cached else None,
        longitude=cached.longitude if cached else None,
        updated_at=cached.updated_at if cached else None,
        eta_minutes=eta_minutes,
        delivery_status=assignment.delivery_request.status,
    )


@router.get(
    "/{order_id}/price-breakdown",
    response_model=DeliveryRequestRead | None,
    summary="Delivery price breakdown for an order (spec §95)",
    responses={404: {"description": "ORDER_NOT_FOUND or DRIVER_LOGISTICS_DISABLED"}},
    dependencies=[Depends(require_driver_logistics_enabled)],
)
def get_price_breakdown(
    order_id: uuid.UUID,
    buyer: BuyerProfile = Depends(require_buyer),
    order_service: OrderService = Depends(get_order_service),
    delivery_service: DeliveryService = Depends(get_delivery_service),
) -> DeliveryRequestRead | None:
    order = order_service.get_owned_buyer_order(buyer, order_id)
    delivery_request = delivery_service.get_delivery_request_for_order(order.id)
    if delivery_request is None:
        return None
    return DeliveryRequestRead.model_validate(delivery_request)


@router.post(
    "/{order_id}/cancel",
    response_model=BuyerOrderRead,
    summary="Cancel my order",
    description="Only allowed from PENDING/CONFIRMED/FARMER_ACCEPTED — later stages reject.",
    responses={
        400: {"description": "INVALID_CANCELLATION"},
        403: {"description": "FORBIDDEN or BUYER_SUSPENDED"},
        404: {"description": "ORDER_NOT_FOUND"},
    },
)
def cancel_order(
    order_id: uuid.UUID,
    payload: OrderCancelRequest,
    buyer: BuyerProfile = Depends(require_active_buyer),
    service: OrderService = Depends(get_order_service),
) -> BuyerOrderRead:
    return service.cancel_order(buyer, order_id, payload)


@router.post(
    "/{order_id}/retry-driver-search",
    response_model=BuyerOrderRead,
    summary="Retry driver search after a 'no driver available' failure (spec §67-68)",
    responses={
        400: {"description": "DELIVERY_SEARCH_NOT_FAILED"},
        403: {"description": "FORBIDDEN or BUYER_SUSPENDED"},
        404: {"description": "ORDER_NOT_FOUND or DRIVER_LOGISTICS_DISABLED"},
    },
    dependencies=[Depends(require_driver_logistics_enabled)],
)
def retry_driver_search(
    order_id: uuid.UUID,
    buyer: BuyerProfile = Depends(require_active_buyer),
    service: OrderService = Depends(get_order_service),
) -> BuyerOrderRead:
    return service.retry_driver_search(buyer, order_id)


@router.post(
    "/{order_id}/pay",
    response_model=PaymentRead,
    status_code=201,
    summary="Pay for an order (mock provider)",
    description=(
        "Amount is always order.total_amount, computed server-side — never a client value. "
        "Supports an `Idempotency-Key` header (Phase 10 spec §10) — a retried request with the "
        "same key returns the original payment instead of creating a duplicate charge attempt."
    ),
    responses={
        400: {"description": "PAYMENT_ALREADY_PAID"},
        403: {"description": "FORBIDDEN or BUYER_SUSPENDED"},
        404: {"description": "ORDER_NOT_FOUND"},
        429: {"description": "PAYMENT_RATE_LIMIT"},
    },
)
def pay_order(
    order_id: uuid.UUID,
    payload: PayOrderRequest = PayOrderRequest(),
    idempotency_key: str | None = Header(None, alias="Idempotency-Key"),
    buyer: BuyerProfile = Depends(require_active_buyer),
    order_service: OrderService = Depends(get_order_service),
    payment_service: PaymentService = Depends(get_payment_service),
    redis_client: redis.Redis = Depends(get_redis),
) -> PaymentRead:
    settings = get_settings()
    if not RateLimitService(redis_client).hit(
        f"payment_rl:{buyer.id}", limit=settings.payment_rate_limit_per_minute, window_seconds=60
    ):
        raise PaymentRateLimitError("Too many payment attempts — try again shortly")

    order = order_service.get_owned_buyer_order(buyer, order_id)
    payment = payment_service.pay(
        order, idempotency_key=idempotency_key, test_scenario=payload.test_scenario
    )
    return PaymentRead.model_validate(payment)


@router.get(
    "/{order_id}/payment",
    response_model=PaymentRead,
    summary="Get this order's payment status",
    responses={404: {"description": "ORDER_NOT_FOUND or PAYMENT_NOT_FOUND"}},
)
def get_payment(
    order_id: uuid.UUID,
    buyer: BuyerProfile = Depends(require_buyer),
    order_service: OrderService = Depends(get_order_service),
    payment_service: PaymentService = Depends(get_payment_service),
) -> PaymentRead:
    order = order_service.get_owned_buyer_order(buyer, order_id)
    payment = payment_service.get_payment(order)
    return PaymentRead.model_validate(payment)


@router.post(
    "/{order_id}/payment/retry",
    response_model=PaymentRead,
    summary="Retry a failed payment",
    responses={
        400: {"description": "PAYMENT_NOT_RETRYABLE"},
        403: {"description": "FORBIDDEN or BUYER_SUSPENDED"},
        404: {"description": "ORDER_NOT_FOUND"},
    },
)
def retry_payment(
    order_id: uuid.UUID,
    buyer: BuyerProfile = Depends(require_active_buyer),
    order_service: OrderService = Depends(get_order_service),
    payment_service: PaymentService = Depends(get_payment_service),
) -> PaymentRead:
    order = order_service.get_owned_buyer_order(buyer, order_id)
    payment = payment_service.retry(order)
    return PaymentRead.model_validate(payment)


@group_router.get("", response_model=Page[OrderGroupRead], summary="List my order groups")
def list_order_groups(
    status: OrderGroupStatus | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    buyer: BuyerProfile = Depends(require_buyer),
    service: OrderService = Depends(get_order_service),
) -> Page[OrderGroupRead]:
    return service.list_buyer_order_groups(
        buyer, status=status, date_from=date_from, date_to=date_to, page=page, page_size=page_size
    )


@group_router.get(
    "/{group_id}",
    response_model=OrderGroupRead,
    summary="Order group detail",
    responses={404: {"description": "ORDER_GROUP_NOT_FOUND"}},
)
def get_order_group(
    group_id: uuid.UUID,
    buyer: BuyerProfile = Depends(require_buyer),
    service: OrderService = Depends(get_order_service),
) -> OrderGroupRead:
    return service.get_buyer_order_group(buyer, group_id)


@group_router.post(
    "/{group_id}/pay",
    response_model=list[PaymentRead],
    status_code=201,
    summary="Pay every unpaid order in this group in one action (spec §22, §68)",
    description=(
        "One buyer click for a multi-farmer checkout — internally still one Payment (and one "
        "set of ledger postings) per farmer's order. Orders already paid are skipped, not "
        "re-charged. Supports `Idempotency-Key` (applied per sub-order)."
    ),
    responses={
        403: {"description": "FORBIDDEN or BUYER_SUSPENDED"},
        404: {"description": "ORDER_GROUP_NOT_FOUND"},
        429: {"description": "PAYMENT_RATE_LIMIT"},
    },
)
def pay_order_group(
    group_id: uuid.UUID,
    payload: PayOrderRequest = PayOrderRequest(),
    idempotency_key: str | None = Header(None, alias="Idempotency-Key"),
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

    group = order_service.order_groups.get_owned(group_id, buyer.id)
    if group is None:
        raise OrderGroupNotFoundError("Order group not found")

    payments = payment_service.pay_group(
        group.orders, idempotency_key=idempotency_key, test_scenario=payload.test_scenario
    )
    return [PaymentRead.model_validate(p) for p in payments]
