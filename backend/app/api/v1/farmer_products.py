"""Farmer's own product CRUD + images (Phase 6 spec §3-13)."""

import uuid

import redis
from fastapi import APIRouter, Depends, File, UploadFile
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.dependencies import get_current_seller_profile
from app.core.exceptions import BulkImportJobNotFoundError
from app.core.redis import get_redis
from app.jobs.tasks import product_bulk_import_job
from app.models.enums import ProductStatus
from app.models.farmer import SellerProfile
from app.models.product import Product
from app.models.product_price_history import ProductPriceHistory
from app.repositories.inventory_transaction_repository import InventoryTransactionRepository
from app.schemas.base import MessageResponse
from app.schemas.pagination import Page
from app.schemas.product import (
    FarmerProductRead,
    InventoryTransactionRead,
    ProductCreate,
    ProductImageRead,
    ProductPriceHistoryRead,
    ProductStatusUpdate,
    ProductUpdate,
)
from app.schemas.product_import import ProductBulkImportJobRead
from app.services.product_image_service import ProductImageService
from app.services.product_import_service import ProductImportService
from app.services.product_service import ProductService

router = APIRouter(prefix="/farmer/products", tags=["farmer-products"])


def get_import_service(db: Session = Depends(get_db)) -> ProductImportService:
    return ProductImportService(db)


def get_product_service(
    db: Session = Depends(get_db), redis_client: redis.Redis = Depends(get_redis)
) -> ProductService:
    return ProductService(db, redis_client)


def get_image_service(db: Session = Depends(get_db)) -> ProductImageService:
    return ProductImageService(db)


def get_inventory_transaction_repository(
    db: Session = Depends(get_db),
) -> InventoryTransactionRepository:
    return InventoryTransactionRepository(db)


@router.post(
    "",
    response_model=FarmerProductRead,
    status_code=201,
    summary="Create a product",
    description=(
        "Only an APPROVED+ACTIVE farmer's product can actually be ACTIVE — otherwise it's "
        "forced to DRAFT regardless of the requested status. SUSPENDED farmers can't create at all."
    ),
    responses={
        400: {"description": "CATEGORY_NOT_FOUND or FARM_NOT_FOUND"},
        403: {"description": "SELLER_SUSPENDED or you don't own the given farm"},
    },
)
def create_product(
    payload: ProductCreate,
    farmer: SellerProfile = Depends(get_current_seller_profile),
    service: ProductService = Depends(get_product_service),
) -> Product:
    return service.create(farmer, payload)


@router.get(
    "",
    response_model=Page[FarmerProductRead],
    summary="List my products",
    description="Every status is visible, unlike the public list (which only shows ACTIVE).",
)
def list_my_products(
    status: ProductStatus | None = None,
    category_id: uuid.UUID | None = None,
    sort: str = "newest",
    page: int = 1,
    page_size: int = 20,
    farmer: SellerProfile = Depends(get_current_seller_profile),
    service: ProductService = Depends(get_product_service),
) -> Page[FarmerProductRead]:
    page_size = min(page_size, 100)
    items, total = service.list_for_farmer(
        farmer, status=status, category_id=category_id, sort=sort, page=page, page_size=page_size
    )
    return Page.of(items, page=page, page_size=page_size, total=total)


@router.post(
    "/bulk-import",
    response_model=ProductBulkImportJobRead,
    status_code=202,
    summary="Bulk-create products from a CSV file (spec §62-64)",
    description=(
        "Columns (header row required): name, category, unit, price, stock, "
        "minimum_quantity — plus optional description, harvest_date, quality_grade, "
        "origin_region. Processed in the background; poll GET .../bulk-import/{job_id}."
    ),
    responses={400: {"description": "BULK_IMPORT_TOO_LARGE"}},
)
async def bulk_import_products(
    file: UploadFile = File(...),
    farmer: SellerProfile = Depends(get_current_seller_profile),
    import_service: ProductImportService = Depends(get_import_service),
) -> ProductBulkImportJobRead:
    content = await file.read()
    job = import_service.create_job(farmer, content=content, settings=get_settings())
    product_bulk_import_job.delay(str(job.id))
    return ProductBulkImportJobRead.model_validate(job)


@router.get(
    "/bulk-import",
    response_model=Page[ProductBulkImportJobRead],
    summary="My bulk-import jobs",
)
def list_bulk_import_jobs(
    page: int = 1,
    page_size: int = 20,
    farmer: SellerProfile = Depends(get_current_seller_profile),
    import_service: ProductImportService = Depends(get_import_service),
) -> Page[ProductBulkImportJobRead]:
    items, total = import_service.list_jobs(farmer, page=page, page_size=page_size)
    return Page.of(
        [ProductBulkImportJobRead.model_validate(j) for j in items],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.get(
    "/bulk-import/{job_id}",
    response_model=ProductBulkImportJobRead,
    summary="Bulk-import job status",
    responses={404: {"description": "BULK_IMPORT_JOB_NOT_FOUND"}},
)
def get_bulk_import_job(
    job_id: uuid.UUID,
    farmer: SellerProfile = Depends(get_current_seller_profile),
    import_service: ProductImportService = Depends(get_import_service),
) -> ProductBulkImportJobRead:
    job = import_service.get_job(farmer, job_id)
    if job is None:
        raise BulkImportJobNotFoundError("Bulk import job not found")
    return ProductBulkImportJobRead.model_validate(job)


@router.get(
    "/{product_id}",
    response_model=FarmerProductRead,
    summary="Get one of my products",
    responses={403: {"description": "FORBIDDEN"}, 404: {"description": "PRODUCT_NOT_FOUND"}},
)
def get_product(
    product_id: uuid.UUID,
    farmer: SellerProfile = Depends(get_current_seller_profile),
    service: ProductService = Depends(get_product_service),
) -> Product:
    return service.get(farmer, product_id)


@router.get(
    "/{product_id}/price-history",
    response_model=list[ProductPriceHistoryRead],
    summary="Price change history (spec §108)",
    responses={403: {"description": "FORBIDDEN"}, 404: {"description": "PRODUCT_NOT_FOUND"}},
)
def get_price_history(
    product_id: uuid.UUID,
    farmer: SellerProfile = Depends(get_current_seller_profile),
    service: ProductService = Depends(get_product_service),
    db: Session = Depends(get_db),
) -> list[ProductPriceHistoryRead]:
    service.get(farmer, product_id)  # ownership check — raises 403/404
    rows = (
        db.query(ProductPriceHistory)
        .filter(ProductPriceHistory.product_id == product_id)
        .order_by(ProductPriceHistory.created_at.desc())
        .all()
    )
    return [ProductPriceHistoryRead.model_validate(r) for r in rows]


@router.get(
    "/{product_id}/inventory-history",
    response_model=list[InventoryTransactionRead],
    summary="Stock change ledger (spec §109-110)",
    responses={403: {"description": "FORBIDDEN"}, 404: {"description": "PRODUCT_NOT_FOUND"}},
)
def get_inventory_history(
    product_id: uuid.UUID,
    farmer: SellerProfile = Depends(get_current_seller_profile),
    service: ProductService = Depends(get_product_service),
    inventory: InventoryTransactionRepository = Depends(get_inventory_transaction_repository),
) -> list[InventoryTransactionRead]:
    service.get(farmer, product_id)  # ownership check — raises 403/404
    return [
        InventoryTransactionRead.model_validate(t) for t in inventory.list_for_product(product_id)
    ]


@router.put(
    "/{product_id}",
    response_model=FarmerProductRead,
    summary="Update one of my products",
    responses={403: {"description": "FORBIDDEN"}, 404: {"description": "PRODUCT_NOT_FOUND"}},
)
def update_product(
    product_id: uuid.UUID,
    payload: ProductUpdate,
    farmer: SellerProfile = Depends(get_current_seller_profile),
    service: ProductService = Depends(get_product_service),
) -> Product:
    return service.update(farmer, product_id, payload)


@router.patch(
    "/{product_id}/status",
    response_model=FarmerProductRead,
    summary="Activate/deactivate/draft a product",
    description="OUT_OF_STOCK can't be set directly — it's derived from available_quantity.",
    responses={403: {"description": "FORBIDDEN"}, 404: {"description": "PRODUCT_NOT_FOUND"}},
)
def set_product_status(
    product_id: uuid.UUID,
    payload: ProductStatusUpdate,
    farmer: SellerProfile = Depends(get_current_seller_profile),
    service: ProductService = Depends(get_product_service),
) -> Product:
    return service.set_status(farmer, product_id, payload)


@router.delete(
    "/{product_id}",
    response_model=MessageResponse,
    summary="Delete or deactivate a product",
    description="Hard-deletes unless past orders reference it — then it's set INACTIVE instead.",
    responses={403: {"description": "FORBIDDEN"}, 404: {"description": "PRODUCT_NOT_FOUND"}},
)
def delete_product(
    product_id: uuid.UUID,
    farmer: SellerProfile = Depends(get_current_seller_profile),
    service: ProductService = Depends(get_product_service),
) -> MessageResponse:
    hard_deleted = service.delete(farmer, product_id)
    message = "Product deleted" if hard_deleted else "Product deactivated (has order history)"
    return MessageResponse(message=message)


@router.post(
    "/{product_id}/images",
    response_model=ProductImageRead,
    status_code=201,
    summary="Upload a product image",
    description="JPG/PNG/WEBP only, max 5MB. Appended after any existing images (sort_order).",
    responses={
        400: {"description": "INVALID_IMAGE_TYPE or IMAGE_TOO_LARGE"},
        403: {"description": "FORBIDDEN"},
        404: {"description": "PRODUCT_NOT_FOUND"},
    },
)
async def upload_product_image(
    product_id: uuid.UUID,
    file: UploadFile = File(...),
    farmer: SellerProfile = Depends(get_current_seller_profile),
    product_service: ProductService = Depends(get_product_service),
    image_service: ProductImageService = Depends(get_image_service),
):
    product = product_service.get(farmer, product_id)
    content = await file.read()
    return image_service.upload(product, content_type=file.content_type or "", content=content)


@router.patch(
    "/{product_id}/images/{image_id}/primary",
    response_model=ProductImageRead,
    summary="Set the main product image (spec §13)",
    responses={
        403: {"description": "FORBIDDEN"},
        404: {"description": "PRODUCT_NOT_FOUND or IMAGE_NOT_FOUND"},
    },
)
def set_primary_product_image(
    product_id: uuid.UUID,
    image_id: uuid.UUID,
    farmer: SellerProfile = Depends(get_current_seller_profile),
    product_service: ProductService = Depends(get_product_service),
    image_service: ProductImageService = Depends(get_image_service),
):
    product = product_service.get(farmer, product_id)
    return image_service.set_primary(product, image_id)


@router.delete(
    "/{product_id}/images/{image_id}",
    response_model=MessageResponse,
    summary="Remove a product image",
    responses={
        403: {"description": "FORBIDDEN"},
        404: {"description": "PRODUCT_NOT_FOUND or IMAGE_NOT_FOUND"},
    },
)
def delete_product_image(
    product_id: uuid.UUID,
    image_id: uuid.UUID,
    farmer: SellerProfile = Depends(get_current_seller_profile),
    product_service: ProductService = Depends(get_product_service),
    image_service: ProductImageService = Depends(get_image_service),
) -> MessageResponse:
    product = product_service.get(farmer, product_id)
    image_service.delete(product, image_id)
    return MessageResponse(message="Image deleted")
