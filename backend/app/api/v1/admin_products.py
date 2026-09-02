"""Admin product moderation (Phase 11 spec §16-17)."""

import uuid

import redis
from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import AdminPrincipal, require_admin_principal
from app.core.redis import get_redis
from app.core.request_utils import client_ip
from app.models.enums import ProductModerationStatus, ProductStatus
from app.repositories.product_report_repository import ProductReportRepository
from app.schemas.pagination import Page
from app.schemas.product import AdminProductRead, ProductModerationUpdate, ProductReportRead
from app.services.audit_service import AuditService
from app.services.product_service import ProductService

router = APIRouter(prefix="/admin/products", tags=["admin"])

_require_read = require_admin_principal("products.read")
_require_moderate = require_admin_principal("products.moderate")


def get_product_service(
    db: Session = Depends(get_db), redis_client: redis.Redis = Depends(get_redis)
) -> ProductService:
    return ProductService(db, redis_client)


def _to_admin_read(product) -> AdminProductRead:
    return AdminProductRead(
        id=product.id,
        name=product.name,
        slug=product.slug,
        status=product.status,
        moderation_status=product.moderation_status,
        rejection_reason=product.rejection_reason,
        price=float(product.price),
        farmer_id=product.farmer_id,
        farmer_business_name=product.farmer.business_name,
        attributes=product.attributes,
        created_at=product.created_at,
    )


@router.get("", response_model=Page[AdminProductRead], summary="List products for moderation")
def list_products(
    moderation_status: ProductModerationStatus | None = None,
    status: ProductStatus | None = None,
    search: str | None = Query(None, max_length=255),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    _principal: AdminPrincipal = Depends(_require_read),
    service: ProductService = Depends(get_product_service),
) -> Page[AdminProductRead]:
    items, total = service.admin_list(
        moderation_status=moderation_status,
        status=status,
        search=search,
        page=page,
        page_size=page_size,
    )
    return Page.of([_to_admin_read(p) for p in items], page=page, page_size=page_size, total=total)


@router.get(
    "/reports", response_model=Page[ProductReportRead], summary="List buyer product reports"
)
def list_product_reports(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    _principal: AdminPrincipal = Depends(_require_read),
    db: Session = Depends(get_db),
) -> Page[ProductReportRead]:
    items, total = ProductReportRepository(db).list_paginated(page=page, page_size=page_size)
    return Page.of(
        [ProductReportRead.model_validate(r) for r in items],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.get(
    "/{product_id}",
    response_model=AdminProductRead,
    summary="Product detail (admin)",
    responses={404: {"description": "PRODUCT_NOT_FOUND"}},
)
def get_product(
    product_id: uuid.UUID,
    _principal: AdminPrincipal = Depends(_require_read),
    service: ProductService = Depends(get_product_service),
) -> AdminProductRead:
    return _to_admin_read(service.admin_get(product_id))


@router.patch(
    "/{product_id}/moderation",
    response_model=AdminProductRead,
    summary="Approve/reject/suspend a product",
    responses={404: {"description": "PRODUCT_NOT_FOUND"}},
)
def moderate_product(
    product_id: uuid.UUID,
    payload: ProductModerationUpdate,
    request: Request,
    principal: AdminPrincipal = Depends(_require_moderate),
    service: ProductService = Depends(get_product_service),
    db: Session = Depends(get_db),
) -> AdminProductRead:
    before = service.admin_get(product_id)
    old_status = before.moderation_status.value
    product = service.admin_moderate(product_id, payload)
    AuditService(db).log(
        principal,
        action=f"PRODUCT_MODERATION_{payload.status.value}",
        entity_type="product",
        entity_id=product.id,
        old_value={"moderation_status": old_status},
        new_value={
            "moderation_status": payload.status.value,
            "rejection_reason": (
                payload.rejection_reason.value if payload.rejection_reason else None
            ),
        },
        ip_address=client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    return _to_admin_read(product)
