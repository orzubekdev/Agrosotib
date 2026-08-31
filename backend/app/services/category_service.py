"""Product categories — public read (list_active) + admin CRUD (Phase 6
spec §11, Phase 11 spec §18). Nested-ready via `parent_id`.

Redis caching (spec §138-139): the public flat-list read is cached —
categories change rarely and are read on every marketplace page load.
Invalidated on any admin create/update/delete, not just left to expire."""

import json
import uuid

import redis
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import (
    CategoryInUseError,
    CategoryNotFoundError,
    InvalidCategoryParentError,
)
from app.models.product import ProductCategory
from app.repositories.category_repository import CategoryRepository
from app.schemas.category import (
    ProductCategoryCreate,
    ProductCategoryRead,
    ProductCategoryTreeRead,
    ProductCategoryUpdate,
)
from app.utils.slugify import unique_slug

_CACHE_KEY = "categories:active:v1"


class CategoryService:
    def __init__(self, db: Session, redis_client: redis.Redis | None = None):
        self.db = db
        self.categories = CategoryRepository(db)
        self.redis = redis_client

    def list_active(self) -> list[ProductCategory]:
        return self.categories.list_active()

    def list_active_cached(self) -> list[ProductCategoryRead]:
        if self.redis is not None:
            cached = self.redis.get(_CACHE_KEY)
            if cached is not None:
                return [ProductCategoryRead.model_validate(c) for c in json.loads(cached)]
        items = [ProductCategoryRead.model_validate(c) for c in self.list_active()]
        if self.redis is not None:
            self.redis.set(
                _CACHE_KEY,
                json.dumps([c.model_dump(mode="json") for c in items]),
                ex=get_settings().category_cache_ttl_seconds,
            )
        return items

    def _invalidate_cache(self) -> None:
        if self.redis is not None:
            self.redis.delete(_CACHE_KEY)

    def list_tree(self) -> list[ProductCategoryTreeRead]:
        """Spec §16 — nested parent-child shape, built in Python from the
        flat active list (same low-cardinality-tree precedent as
        `CategoryRepository.is_descendant`, no recursive CTE needed)."""
        categories = self.categories.list_active()
        by_parent: dict[uuid.UUID | None, list[ProductCategory]] = {}
        for category in categories:
            by_parent.setdefault(category.parent_id, []).append(category)

        def _build(parent_id: uuid.UUID | None) -> list[ProductCategoryTreeRead]:
            return [
                ProductCategoryTreeRead(
                    id=c.id,
                    name=c.name,
                    slug=c.slug,
                    description=c.description,
                    image_url=c.image_url,
                    sort_order=c.sort_order,
                    children=_build(c.id),
                )
                for c in by_parent.get(parent_id, [])
            ]

        return _build(None)

    def list_all(self) -> list[ProductCategory]:
        return self.categories.list_all()

    def get(self, category_id: uuid.UUID) -> ProductCategory:
        category = self.categories.get(category_id)
        if category is None:
            raise CategoryNotFoundError("Category not found")
        return category

    def create(self, payload: ProductCategoryCreate) -> ProductCategory:
        if payload.parent_id is not None:
            self.get(payload.parent_id)  # 404s if the parent doesn't exist
        slug = payload.slug or unique_slug(payload.name, slug_exists=self._slug_exists)
        category = ProductCategory(
            name=payload.name,
            slug=slug,
            description=payload.description,
            parent_id=payload.parent_id,
            image_url=payload.image_url,
            sort_order=payload.sort_order,
        )
        self.categories.create(category)
        self.db.commit()
        self._invalidate_cache()
        return category

    def update(self, category_id: uuid.UUID, payload: ProductCategoryUpdate) -> ProductCategory:
        category = self.get(category_id)
        if payload.parent_id is not None:
            self.get(payload.parent_id)
            if self.categories.is_descendant(payload.parent_id, of=category.id):
                raise InvalidCategoryParentError(
                    "A category cannot be parented to itself or one of its own descendants"
                )
            category.parent_id = payload.parent_id
        if payload.name is not None:
            category.name = payload.name
        if payload.description is not None:
            category.description = payload.description
        if payload.is_active is not None:
            category.is_active = payload.is_active
        if payload.image_url is not None:
            category.image_url = payload.image_url
        if payload.sort_order is not None:
            category.sort_order = payload.sort_order
        self.db.commit()
        self._invalidate_cache()
        return category

    def delete(self, category_id: uuid.UUID) -> None:
        """Hard delete only if nothing references it — mirrors the product
        soft-delete precedent's spirit (never orphan/silently cascade real
        data) rather than reusing it literally, since a category has no
        natural "INACTIVE, hidden but historical" state products already
        need (spec doesn't ask for category history)."""
        category = self.get(category_id)
        if self.categories.has_products(category_id):
            raise CategoryInUseError("Category has products assigned to it")
        if self.categories.has_children(category_id):
            raise CategoryInUseError("Category has child categories")
        self.categories.delete(category)
        self.db.commit()
        self._invalidate_cache()

    def _slug_exists(self, slug: str) -> bool:
        return self.categories.get_by_slug(slug) is not None
