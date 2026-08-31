"""Admin category CRUD, nested-ready (Phase 6 spec §11, Phase 11 spec §18)."""

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_permission
from app.models.user import User
from app.schemas.base import MessageResponse
from app.schemas.category import (
    ProductCategoryCreate,
    ProductCategoryRead,
    ProductCategoryUpdate,
)
from app.services.category_service import CategoryService

router = APIRouter(prefix="/admin/categories", tags=["admin"])

_require_manage = require_permission("categories.manage")


def get_category_service(db: Session = Depends(get_db)) -> CategoryService:
    return CategoryService(db)


@router.get("", response_model=list[ProductCategoryRead], summary="List all categories (admin)")
def list_categories(
    _admin: User = Depends(_require_manage),
    service: CategoryService = Depends(get_category_service),
) -> list[ProductCategoryRead]:
    return service.list_all()


@router.post(
    "",
    response_model=ProductCategoryRead,
    status_code=201,
    summary="Create a category",
    responses={404: {"description": "CATEGORY_NOT_FOUND (bad parent_id)"}},
)
def create_category(
    payload: ProductCategoryCreate,
    _admin: User = Depends(_require_manage),
    service: CategoryService = Depends(get_category_service),
) -> ProductCategoryRead:
    return service.create(payload)


@router.patch(
    "/{category_id}",
    response_model=ProductCategoryRead,
    summary="Update a category",
    responses={
        400: {"description": "INVALID_CATEGORY_PARENT"},
        404: {"description": "CATEGORY_NOT_FOUND"},
    },
)
def update_category(
    category_id: uuid.UUID,
    payload: ProductCategoryUpdate,
    _admin: User = Depends(_require_manage),
    service: CategoryService = Depends(get_category_service),
) -> ProductCategoryRead:
    return service.update(category_id, payload)


@router.delete(
    "/{category_id}",
    response_model=MessageResponse,
    summary="Delete a category (only if empty)",
    responses={
        400: {"description": "CATEGORY_IN_USE"},
        404: {"description": "CATEGORY_NOT_FOUND"},
    },
)
def delete_category(
    category_id: uuid.UUID,
    _admin: User = Depends(_require_manage),
    service: CategoryService = Depends(get_category_service),
) -> MessageResponse:
    service.delete(category_id)
    return MessageResponse(message="Category deleted")
