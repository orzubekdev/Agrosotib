import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_buyer
from app.models.address import Address
from app.models.buyer import BuyerProfile
from app.schemas.address import AddressCreate, AddressRead, AddressUpdate
from app.schemas.buyer import BuyerDashboardResponse, BuyerProfileRead, BuyerProfileUpdate
from app.services.address_service import AddressService
from app.services.buyer_service import BuyerService

router = APIRouter(prefix="/buyer", tags=["buyer"])


def get_buyer_service(db: Session = Depends(get_db)) -> BuyerService:
    return BuyerService(db)


def get_address_service(db: Session = Depends(get_db)) -> AddressService:
    return AddressService(db)


def _to_profile_read(buyer: BuyerProfile) -> BuyerProfileRead:
    return BuyerProfileRead(
        id=buyer.id,
        user_id=buyer.user_id,
        company_name=buyer.company_name,
        business_type=buyer.business_type,
        tax_id=buyer.tax_id,
        description=buyer.description,
        phone=buyer.user.phone,
        full_name=buyer.user.full_name,
        rating=float(buyer.rating),
        status=buyer.status,
        created_at=buyer.created_at,
        updated_at=buyer.updated_at,
    )


@router.get(
    "/profile",
    response_model=BuyerProfileRead,
    summary="Get my buyer profile",
    description="Requires role=BUYER. Phone/full_name are read-only (owned by the auth identity).",
    responses={401: {"description": "UNAUTHORIZED"}, 403: {"description": "FORBIDDEN"}},
)
def get_profile(buyer: BuyerProfile = Depends(require_buyer)) -> BuyerProfileRead:
    return _to_profile_read(buyer)


@router.put(
    "/profile",
    response_model=BuyerProfileRead,
    summary="Update my buyer profile",
    description="company_name, business_type, tax_id, description — phone is never editable here.",
    responses={401: {"description": "UNAUTHORIZED"}, 403: {"description": "FORBIDDEN"}},
)
def update_profile(
    payload: BuyerProfileUpdate,
    buyer: BuyerProfile = Depends(require_buyer),
    service: BuyerService = Depends(get_buyer_service),
) -> BuyerProfileRead:
    return _to_profile_read(service.update_profile(buyer, payload))


@router.get(
    "/dashboard",
    response_model=BuyerDashboardResponse,
    summary="My dashboard statistics",
    description="All numbers are computed live from orders/favorites/addresses, never hardcoded.",
)
def dashboard(
    buyer: BuyerProfile = Depends(require_buyer),
    service: BuyerService = Depends(get_buyer_service),
) -> BuyerDashboardResponse:
    return service.get_dashboard(buyer)


@router.post(
    "/addresses",
    response_model=AddressRead,
    status_code=201,
    summary="Add an address",
    description="Set is_default=true to make this the default — any previous default is cleared.",
    responses={400: {"description": "INVALID_LOCATION"}},
)
def create_address(
    payload: AddressCreate,
    buyer: BuyerProfile = Depends(require_buyer),
    service: AddressService = Depends(get_address_service),
) -> Address:
    return service.create(buyer.user, payload)


@router.get("/addresses", response_model=list[AddressRead], summary="List my addresses")
def list_addresses(
    buyer: BuyerProfile = Depends(require_buyer),
    service: AddressService = Depends(get_address_service),
) -> list[Address]:
    return service.list_for_user(buyer.user)


@router.get(
    "/addresses/{address_id}",
    response_model=AddressRead,
    summary="Get one of my addresses",
    responses={403: {"description": "FORBIDDEN"}, 404: {"description": "ADDRESS_NOT_FOUND"}},
)
def get_address(
    address_id: uuid.UUID,
    buyer: BuyerProfile = Depends(require_buyer),
    service: AddressService = Depends(get_address_service),
) -> Address:
    return service.get(buyer.user, address_id)


@router.put(
    "/addresses/{address_id}",
    response_model=AddressRead,
    summary="Update one of my addresses",
    responses={
        400: {"description": "INVALID_LOCATION"},
        403: {"description": "FORBIDDEN"},
        404: {"description": "ADDRESS_NOT_FOUND"},
    },
)
def update_address(
    address_id: uuid.UUID,
    payload: AddressUpdate,
    buyer: BuyerProfile = Depends(require_buyer),
    service: AddressService = Depends(get_address_service),
) -> Address:
    return service.update(buyer.user, address_id, payload)


@router.delete(
    "/addresses/{address_id}",
    status_code=204,
    summary="Remove one of my addresses",
    responses={403: {"description": "FORBIDDEN"}, 404: {"description": "ADDRESS_NOT_FOUND"}},
)
def delete_address(
    address_id: uuid.UUID,
    buyer: BuyerProfile = Depends(require_buyer),
    service: AddressService = Depends(get_address_service),
) -> None:
    service.delete(buyer.user, address_id)
