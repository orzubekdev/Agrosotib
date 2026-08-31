"""Buyer cart. Mutations require an ACTIVE buyer; viewing works even
suspended (mirrors Phase 5's favorites read/write split)."""

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_active_buyer, require_buyer
from app.models.buyer import BuyerProfile
from app.schemas.base import MessageResponse
from app.schemas.cart import CartItemCreate, CartItemUpdate, CartRead, CartValidationResult
from app.services.cart_service import CartService

router = APIRouter(prefix="/buyer/cart", tags=["cart"])


def get_cart_service(db: Session = Depends(get_db)) -> CartService:
    return CartService(db)


@router.get("", response_model=CartRead, summary="Get my cart")
def get_cart(
    buyer: BuyerProfile = Depends(require_buyer),
    service: CartService = Depends(get_cart_service),
) -> CartRead:
    return service.get_cart_view(buyer)


@router.post(
    "/items",
    response_model=CartRead,
    status_code=201,
    summary="Add an item to my cart",
    description=(
        "If the product is already in the cart, quantities are combined. Product must be "
        "ACTIVE; quantity must be between the product's minimum order quantity and its stock."
    ),
    responses={
        400: {"description": "PRODUCT_INACTIVE, QUANTITY_TOO_LOW, or QUANTITY_TOO_HIGH"},
        403: {"description": "BUYER_SUSPENDED"},
        404: {"description": "PRODUCT_NOT_FOUND"},
    },
)
def add_item(
    payload: CartItemCreate,
    buyer: BuyerProfile = Depends(require_active_buyer),
    service: CartService = Depends(get_cart_service),
) -> CartRead:
    service.add_item(buyer, payload)
    return service.get_cart_view(buyer)


@router.put(
    "/items/{item_id}",
    response_model=CartRead,
    summary="Change a cart item's quantity",
    responses={
        400: {"description": "PRODUCT_INACTIVE, QUANTITY_TOO_LOW, or QUANTITY_TOO_HIGH"},
        403: {"description": "FORBIDDEN or BUYER_SUSPENDED"},
        404: {"description": "CART_ITEM_NOT_FOUND"},
    },
)
def update_item(
    item_id: uuid.UUID,
    payload: CartItemUpdate,
    buyer: BuyerProfile = Depends(require_active_buyer),
    service: CartService = Depends(get_cart_service),
) -> CartRead:
    service.update_item(buyer, item_id, payload)
    return service.get_cart_view(buyer)


@router.delete(
    "/items/{item_id}",
    response_model=CartRead,
    summary="Remove an item from my cart",
    responses={
        403: {"description": "FORBIDDEN or BUYER_SUSPENDED"},
        404: {"description": "CART_ITEM_NOT_FOUND"},
    },
)
def remove_item(
    item_id: uuid.UUID,
    buyer: BuyerProfile = Depends(require_active_buyer),
    service: CartService = Depends(get_cart_service),
) -> CartRead:
    service.remove_item(buyer, item_id)
    return service.get_cart_view(buyer)


@router.delete("", response_model=MessageResponse, summary="Clear my cart")
def clear_cart(
    buyer: BuyerProfile = Depends(require_active_buyer),
    service: CartService = Depends(get_cart_service),
) -> MessageResponse:
    service.clear(buyer)
    return MessageResponse(message="Cart cleared")


@router.get(
    "/validate",
    response_model=CartValidationResult,
    summary="Pre-checkout validation",
    description=(
        "Checks every item: product ACTIVE, farmer APPROVED+ACTIVE, quantity within bounds, "
        "price unchanged. Doesn't create an order — checkout itself is Phase 7 (spec §28)."
    ),
    responses={400: {"description": "CART_EMPTY"}},
)
def validate_cart(
    buyer: BuyerProfile = Depends(require_buyer),
    service: CartService = Depends(get_cart_service),
) -> CartValidationResult:
    return service.validate_for_checkout(buyer)
