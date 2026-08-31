import uuid

from sqlalchemy import select
from sqlalchemy.orm import joinedload

from app.models.cart import Cart, CartItem
from app.models.product import Product
from app.repositories.base import BaseRepository


class CartRepository(BaseRepository[Cart]):
    model = Cart

    def get_by_buyer(self, buyer_id: uuid.UUID) -> Cart | None:
        return self.db.scalars(select(Cart).where(Cart.buyer_id == buyer_id)).first()


class CartItemRepository(BaseRepository[CartItem]):
    model = CartItem

    def get_by_cart_and_product(self, cart_id: uuid.UUID, product_id: uuid.UUID) -> CartItem | None:
        return self.db.scalars(
            select(CartItem).where(CartItem.cart_id == cart_id, CartItem.product_id == product_id)
        ).first()

    def list_by_cart(self, cart_id: uuid.UUID) -> list[CartItem]:
        """Eager-loads `product` (+ its images) in one query — the cart
        response always needs the product's current price/stock/image, so
        this avoids an N+1 per item (Phase 6 spec §46)."""
        stmt = (
            select(CartItem)
            .where(CartItem.cart_id == cart_id)
            .options(joinedload(CartItem.product).selectinload(Product.images))
            .order_by(CartItem.created_at)
        )
        return list(self.db.scalars(stmt).unique())
