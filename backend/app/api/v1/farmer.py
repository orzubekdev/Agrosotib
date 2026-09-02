import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_seller_profile
from app.models.farmer import Farm, SellerProfile
from app.schemas.base import MessageResponse
from app.schemas.farm import FarmCreate, FarmRead, FarmUpdate
from app.schemas.farmer import (
    PublicSellerProfileRead,
    SellerDashboardResponse,
    SellerProfileRead,
    SellerProfileUpdate,
)
from app.services.farm_service import FarmService
from app.services.farmer_service import SellerService

router = APIRouter(prefix="/farmer", tags=["farmer"])
public_router = APIRouter(prefix="/farmers", tags=["farmers"])


def get_farm_service(db: Session = Depends(get_db)) -> FarmService:
    return FarmService(db)


def get_farmer_service(db: Session = Depends(get_db)) -> SellerService:
    return SellerService(db)


def _to_profile_read(farmer: SellerProfile) -> SellerProfileRead:
    return SellerProfileRead(
        id=farmer.id,
        user_id=farmer.user_id,
        business_name=farmer.business_name,
        description=farmer.description,
        phone=farmer.user.phone,
        full_name=farmer.user.full_name,
        rating=float(farmer.rating),
        total_sales=float(farmer.total_sales),
        verification_status=farmer.verification_status,
        status=farmer.status,
        created_at=farmer.created_at,
        updated_at=farmer.updated_at,
    )


@router.get(
    "/profile",
    response_model=SellerProfileRead,
    summary="Get my farmer profile",
    description="Requires role=FARMER. Phone/full_name are read-only (owned by the auth identity).",
    responses={401: {"description": "UNAUTHORIZED"}, 403: {"description": "FORBIDDEN"}},
)
def get_profile(farmer: SellerProfile = Depends(get_current_seller_profile)) -> SellerProfileRead:
    return _to_profile_read(farmer)


@router.put(
    "/profile",
    response_model=SellerProfileRead,
    summary="Update my farmer profile",
    description="Only business_name and description are editable here.",
    responses={401: {"description": "UNAUTHORIZED"}, 403: {"description": "FORBIDDEN"}},
)
def update_profile(
    payload: SellerProfileUpdate,
    farmer: SellerProfile = Depends(get_current_seller_profile),
    service: SellerService = Depends(get_farmer_service),
) -> SellerProfileRead:
    return _to_profile_read(service.update_profile(farmer, payload))


@router.post(
    "/farms",
    response_model=FarmRead,
    status_code=201,
    summary="Add a farm",
    description=(
        "Attach an existing address via address_id, or create one inline via "
        "`address`. Coordinates are validated server-side (INVALID_LOCATION) "
        "independently of area_hectare (INVALID_AREA)."
    ),
    responses={400: {"description": "INVALID_LOCATION or INVALID_AREA"}},
)
def create_farm(
    payload: FarmCreate,
    farmer: SellerProfile = Depends(get_current_seller_profile),
    service: FarmService = Depends(get_farm_service),
) -> Farm:
    return service.create(farmer, payload)


@router.get("/farms", response_model=list[FarmRead], summary="List my farms")
def list_farms(
    farmer: SellerProfile = Depends(get_current_seller_profile),
    service: FarmService = Depends(get_farm_service),
) -> list[Farm]:
    return service.list_for_farmer(farmer)


@router.get(
    "/farms/{farm_id}",
    response_model=FarmRead,
    summary="Get one of my farms",
    responses={
        403: {"description": "FORBIDDEN — farm belongs to another farmer"},
        404: {"description": "FARM_NOT_FOUND"},
    },
)
def get_farm(
    farm_id: uuid.UUID,
    farmer: SellerProfile = Depends(get_current_seller_profile),
    service: FarmService = Depends(get_farm_service),
) -> Farm:
    return service.get(farmer, farm_id)


@router.put(
    "/farms/{farm_id}",
    response_model=FarmRead,
    summary="Update one of my farms",
    responses={403: {"description": "FORBIDDEN"}, 404: {"description": "FARM_NOT_FOUND"}},
)
def update_farm(
    farm_id: uuid.UUID,
    payload: FarmUpdate,
    farmer: SellerProfile = Depends(get_current_seller_profile),
    service: FarmService = Depends(get_farm_service),
) -> Farm:
    return service.update(farmer, farm_id, payload)


@router.delete(
    "/farms/{farm_id}",
    response_model=MessageResponse,
    summary="Remove one of my farms",
    description=(
        "Hard-deletes the farm unless it has products attached, in which "
        "case it is deactivated instead so historical order data stays intact."
    ),
    responses={403: {"description": "FORBIDDEN"}, 404: {"description": "FARM_NOT_FOUND"}},
)
def delete_farm(
    farm_id: uuid.UUID,
    farmer: SellerProfile = Depends(get_current_seller_profile),
    service: FarmService = Depends(get_farm_service),
) -> MessageResponse:
    hard_deleted = service.delete(farmer, farm_id)
    message = "Farm deleted" if hard_deleted else "Farm deactivated (has product history)"
    return MessageResponse(message=message)


@router.get(
    "/dashboard",
    response_model=SellerDashboardResponse,
    summary="My dashboard statistics",
    description="All numbers are computed live from products/orders/transactions, never hardcoded.",
)
def dashboard(
    farmer: SellerProfile = Depends(get_current_seller_profile),
    service: SellerService = Depends(get_farmer_service),
) -> SellerDashboardResponse:
    return service.get_dashboard(farmer)


@public_router.get(
    "/{farmer_id}",
    response_model=PublicSellerProfileRead,
    summary="Public farmer profile (buyer-facing)",
    description="No auth required. Never exposes phone, exact coordinates, or financial data.",
    responses={404: {"description": "SELLER_NOT_FOUND"}},
)
def public_profile(
    farmer_id: uuid.UUID, service: SellerService = Depends(get_farmer_service)
) -> PublicSellerProfileRead:
    return service.get_public_profile(farmer_id)
