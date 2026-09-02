"""Buyer favorites — farmers and products. Adding is idempotent (POST twice
= still just one favorite); listing works for a suspended buyer, but
add/remove require an ACTIVE one (Phase 5 spec §16-17, §19)."""

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_active_buyer, require_buyer
from app.models.buyer import BuyerProfile
from app.schemas.base import MessageResponse
from app.schemas.favorite import FavoriteFarmerRead, FavoriteProductRead
from app.schemas.pagination import Page
from app.services.favorite_service import FavoriteService

router = APIRouter(prefix="/buyer/favorites", tags=["favorites"])


def get_favorite_service(db: Session = Depends(get_db)) -> FavoriteService:
    return FavoriteService(db)


@router.post(
    "/farmer/{farmer_id}",
    response_model=MessageResponse,
    summary="Favorite a farmer",
    description="Idempotent — favoriting an already-favorited farmer just succeeds again.",
    responses={
        403: {"description": "FORBIDDEN or BUYER_SUSPENDED"},
        404: {"description": "SELLER_NOT_FOUND"},
    },
)
def favorite_farmer(
    farmer_id: uuid.UUID,
    buyer: BuyerProfile = Depends(require_active_buyer),
    service: FavoriteService = Depends(get_favorite_service),
) -> MessageResponse:
    service.add_farmer_favorite(buyer, farmer_id)
    return MessageResponse(message="Farmer favorited")


@router.delete(
    "/farmer/{farmer_id}",
    response_model=MessageResponse,
    summary="Unfavorite a farmer",
    responses={
        403: {"description": "FORBIDDEN or BUYER_SUSPENDED"},
        404: {"description": "FAVORITE_NOT_FOUND"},
    },
)
def unfavorite_farmer(
    farmer_id: uuid.UUID,
    buyer: BuyerProfile = Depends(require_active_buyer),
    service: FavoriteService = Depends(get_favorite_service),
) -> MessageResponse:
    service.remove_farmer_favorite(buyer, farmer_id)
    return MessageResponse(message="Farmer unfavorited")


@router.post(
    "/product/{product_id}",
    response_model=MessageResponse,
    summary="Favorite a product",
    description="Idempotent. 404s if the product doesn't exist.",
    responses={
        403: {"description": "FORBIDDEN or BUYER_SUSPENDED"},
        404: {"description": "PRODUCT_NOT_FOUND"},
    },
)
def favorite_product(
    product_id: uuid.UUID,
    buyer: BuyerProfile = Depends(require_active_buyer),
    service: FavoriteService = Depends(get_favorite_service),
) -> MessageResponse:
    service.add_product_favorite(buyer, product_id)
    return MessageResponse(message="Product favorited")


@router.delete(
    "/product/{product_id}",
    response_model=MessageResponse,
    summary="Unfavorite a product",
    responses={
        403: {"description": "FORBIDDEN or BUYER_SUSPENDED"},
        404: {"description": "FAVORITE_NOT_FOUND"},
    },
)
def unfavorite_product(
    product_id: uuid.UUID,
    buyer: BuyerProfile = Depends(require_active_buyer),
    service: FavoriteService = Depends(get_favorite_service),
) -> MessageResponse:
    service.remove_product_favorite(buyer, product_id)
    return MessageResponse(message="Product unfavorited")


@router.get(
    "/farmers",
    response_model=Page[FavoriteFarmerRead],
    summary="List my favorite farmers",
)
def list_favorite_farmers(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    buyer: BuyerProfile = Depends(require_buyer),
    service: FavoriteService = Depends(get_favorite_service),
) -> Page[FavoriteFarmerRead]:
    return service.list_farmer_favorites(buyer, page=page, page_size=page_size)


@router.get(
    "/products",
    response_model=Page[FavoriteProductRead],
    summary="List my favorite products",
)
def list_favorite_products(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    buyer: BuyerProfile = Depends(require_buyer),
    service: FavoriteService = Depends(get_favorite_service),
) -> Page[FavoriteProductRead]:
    return service.list_product_favorites(buyer, page=page, page_size=page_size)
