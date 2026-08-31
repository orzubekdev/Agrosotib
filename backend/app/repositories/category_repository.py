import uuid

from sqlalchemy import func, select

from app.models.product import Product, ProductCategory
from app.repositories.base import BaseRepository


class CategoryRepository(BaseRepository[ProductCategory]):
    model = ProductCategory

    def get_by_slug(self, slug: str) -> ProductCategory | None:
        return self.db.scalars(select(ProductCategory).where(ProductCategory.slug == slug)).first()

    def list_active(self) -> list[ProductCategory]:
        return list(
            self.db.scalars(
                select(ProductCategory)
                .where(ProductCategory.is_active.is_(True))
                .order_by(ProductCategory.sort_order, ProductCategory.name)
            )
        )

    def list_all(self) -> list[ProductCategory]:
        """Admin category management (spec §18) — includes inactive ones,
        unlike `list_active()` (public marketplace listing)."""
        return list(
            self.db.scalars(
                select(ProductCategory).order_by(ProductCategory.sort_order, ProductCategory.name)
            )
        )

    def has_products(self, category_id: uuid.UUID) -> bool:
        return (
            self.db.scalar(
                select(func.count()).select_from(Product).where(Product.category_id == category_id)
            )
            or 0
        ) > 0

    def has_children(self, category_id: uuid.UUID) -> bool:
        return (
            self.db.scalar(
                select(func.count())
                .select_from(ProductCategory)
                .where(ProductCategory.parent_id == category_id)
            )
            or 0
        ) > 0

    def is_descendant(self, category_id: uuid.UUID, *, of: uuid.UUID) -> bool:
        """True if `category_id` is `of` itself or anywhere in its subtree —
        used to reject a re-parent that would create a cycle. Walked in
        Python (categories are a shallow, low-cardinality tree — a MVP-scale
        admin panel doesn't need a recursive CTE for this)."""
        if category_id == of:
            return True
        children = list(
            self.db.scalars(select(ProductCategory.id).where(ProductCategory.parent_id == of))
        )
        return any(self.is_descendant(category_id, of=child_id) for child_id in children)
