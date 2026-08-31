import uuid

import redis
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.redis import get_redis
from app.models.product import ProductCategory
from app.schemas.category import ProductCategoryRead, ProductCategoryTreeRead
from app.services.category_service import CategoryService

router = APIRouter(prefix="/categories", tags=["categories"])


def get_category_service(
    db: Session = Depends(get_db), redis_client: redis.Redis = Depends(get_redis)
) -> CategoryService:
    return CategoryService(db, redis_client)


@router.get(
    "",
    response_model=list[ProductCategoryRead],
    summary="List active product categories",
)
def list_categories(
    service: CategoryService = Depends(get_category_service),
) -> list[ProductCategoryRead]:
    return service.list_active_cached()


@router.get(
    "/tree",
    response_model=list[ProductCategoryTreeRead],
    summary="Active product categories as a parent-child tree",
)
def list_categories_tree(
    service: CategoryService = Depends(get_category_service),
) -> list[ProductCategoryTreeRead]:
    return service.list_tree()


@router.get(
    "/{category_id}",
    response_model=ProductCategoryRead,
    summary="Get one category",
    responses={404: {"description": "CATEGORY_NOT_FOUND"}},
)
def get_category(
    category_id: uuid.UUID,
    service: CategoryService = Depends(get_category_service),
) -> ProductCategory:
    return service.get(category_id)
