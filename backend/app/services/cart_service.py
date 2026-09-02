"""Buyer cart. Deliberately multi-farmer (Phase 6 spec §26) — nothing here
groups items by farmer; that split happens at checkout (Phase 7) using
`validate_for_checkout` as the pre-flight check.

`price_snapshot` is captured once when an item is added and never silently
rewritten — that's what makes "has the price changed since I added this?"
(spec §27) detectable at all.
"""

import uuid
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core.exceptions import (
    CartEmptyError,
    CartItemNotFoundError,
    ForbiddenError,
    ProductInactiveError,
    ProductNotFoundError,
    QuantityTooHighError,
    QuantityTooLowError,
)
from app.models.buyer import BuyerProfile
from app.models.cart import Cart, CartItem
from app.models.enums import (
    AnalyticsActorType,
    AnalyticsEntityType,
    AnalyticsEventType,
    FarmerStatus,
    ProductStatus,
    VerificationStatus,
)
from app.repositories.cart_repository import CartItemRepository, CartRepository
from app.repositories.product_repository import ProductRepository
from app.schemas.cart import (
    CartItemCreate,
    CartItemRead,
    CartItemUpdate,
    CartProductSummary,
    CartRead,
    CartValidationIssue,
    CartValidationResult,
)
from app.services.analytics_event_service import AnalyticsEventService
from app.services.price_tier_service import calculate_unit_price


def _primary_image_url(product) -> str | None:
    if not product.images:
        return None
    primary = next((img for img in product.images if img.is_primary), None)
    return (primary or product.images[0]).image_url


class CartService:
    def __init__(self, db: Session):
        self.db = db
        self.carts = CartRepository(db)
        self.cart_items = CartItemRepository(db)
        self.products = ProductRepository(db)
        self.analytics = AnalyticsEventService(db)

    def _get_or_create_cart(self, buyer: BuyerProfile) -> Cart:
        cart = self.carts.get_by_buyer(buyer.id)
        if cart is None:
            cart = Cart(buyer_id=buyer.id)
            self.carts.create(cart)
            self.db.commit()
        return cart

    def _get_owned_item(self, buyer: BuyerProfile, item_id: uuid.UUID) -> CartItem:
        item = self.cart_items.get(item_id)
        if item is None:
            raise CartItemNotFoundError("Cart item not found")
        if item.cart.buyer_id != buyer.id:
            raise ForbiddenError("You do not have access to this cart item")
        return item

    def _check_quantity_bounds(self, product, quantity: float) -> None:
        if quantity < float(product.minimum_order_quantity):
            raise QuantityTooLowError(
                f"Minimum order quantity for {product.name} is {product.minimum_order_quantity}"
            )
        if quantity > float(product.available_quantity):
            raise QuantityTooHighError(
                f"Only {product.available_quantity} of {product.name} available"
            )

    def add_item(self, buyer: BuyerProfile, payload: CartItemCreate) -> CartItem:
        product = self.products.get(payload.product_id)
        if product is None:
            raise ProductNotFoundError("Product not found")
        if product.status != ProductStatus.ACTIVE:
            raise ProductInactiveError(f"{product.name} is not available")

        cart = self._get_or_create_cart(buyer)
        existing = self.cart_items.get_by_cart_and_product(cart.id, product.id)
        new_total_quantity = float(payload.quantity) + (float(existing.quantity) if existing else 0)
        self._check_quantity_bounds(product, new_total_quantity)

        # Wholesale tiers (spec §8-10) are keyed on the total quantity of
        # this product in the cart, not the quantity of this one add —
        # recomputed here on every add, same as update_item, since the
        # applicable bracket can change either direction as the total moves.
        if existing is not None:
            existing.quantity = new_total_quantity
            existing.price_snapshot = calculate_unit_price(product, new_total_quantity)
            self.db.commit()
            return existing

        item = CartItem(
            cart_id=cart.id,
            product_id=product.id,
            quantity=payload.quantity,
            price_snapshot=calculate_unit_price(product, new_total_quantity),
        )
        self.cart_items.create(item)
        # Funnel's CART stage (Phase 19 spec §49) — fired once per distinct
        # product entering the cart, not on every quantity bump (that's
        # still the same "this buyer has this product in their cart"
        # funnel-progression fact, already true from the first add).
        self.analytics.track(
            AnalyticsEventType.CART_CREATED,
            actor_type=AnalyticsActorType.BUYER,
            entity_type=AnalyticsEntityType.CART,
            user_id=buyer.user_id,
            entity_id=cart.id,
        )
        self.db.commit()
        return item

    def update_item(
        self, buyer: BuyerProfile, item_id: uuid.UUID, payload: CartItemUpdate
    ) -> CartItem:
        item = self._get_owned_item(buyer, item_id)
        product = item.product
        if product.status != ProductStatus.ACTIVE:
            raise ProductInactiveError(f"{product.name} is not available")
        self._check_quantity_bounds(product, payload.quantity)

        item.quantity = payload.quantity
        item.price_snapshot = calculate_unit_price(product, float(payload.quantity))
        self.db.commit()
        return item

    def remove_item(self, buyer: BuyerProfile, item_id: uuid.UUID) -> None:
        item = self._get_owned_item(buyer, item_id)
        self.cart_items.delete(item)
        self.db.commit()

    def clear(self, buyer: BuyerProfile) -> None:
        cart = self._get_or_create_cart(buyer)
        for item in self.cart_items.list_by_cart(cart.id):
            self.db.delete(item)
        self.db.commit()

    def _to_item_read(self, item: CartItem) -> CartItemRead:
        product = item.product
        current_price = float(calculate_unit_price(product, float(item.quantity)))
        price_snapshot = float(item.price_snapshot)
        return CartItemRead(
            id=item.id,
            cart_id=item.cart_id,
            product_id=item.product_id,
            quantity=float(item.quantity),
            price_snapshot=price_snapshot,
            subtotal=float(item.quantity) * price_snapshot,
            price_changed=current_price != price_snapshot,
            product=CartProductSummary(
                id=product.id,
                name=product.name,
                slug=product.slug,
                unit=product.unit,
                current_price=current_price,
                available_quantity=float(product.available_quantity),
                minimum_order_quantity=float(product.minimum_order_quantity),
                is_active=product.status == ProductStatus.ACTIVE,
                image_url=_primary_image_url(product),
            ),
            created_at=item.created_at,
            updated_at=item.updated_at,
        )

    def get_cart_view(self, buyer: BuyerProfile) -> CartRead:
        cart = self._get_or_create_cart(buyer)
        items = self.cart_items.list_by_cart(cart.id)
        item_reads = [self._to_item_read(item) for item in items]
        return CartRead(
            id=cart.id,
            buyer_id=cart.buyer_id,
            items=item_reads,
            items_total=sum(i.subtotal for i in item_reads),
            farmers_count=len({item.product.farmer_id for item in items}),
            created_at=cart.created_at,
            updated_at=cart.updated_at,
        )

    def validate_for_checkout(self, buyer: BuyerProfile) -> CartValidationResult:
        """Pre-flight check for the checkout endpoint Phase 7 will add — no
        order is created here (spec §28)."""
        cart = self._get_or_create_cart(buyer)
        items = self.cart_items.list_by_cart(cart.id)
        if not items:
            raise CartEmptyError("Cart is empty")

        issues: list[CartValidationIssue] = []
        for item in items:
            product = item.product
            farmer = product.farmer

            if product.status != ProductStatus.ACTIVE:
                issues.append(
                    CartValidationIssue(
                        cart_item_id=item.id,
                        product_id=product.id,
                        code="PRODUCT_INACTIVE",
                        message=f"{product.name} is no longer available",
                    )
                )
                continue

            if farmer.verification_status != VerificationStatus.APPROVED:
                issues.append(
                    CartValidationIssue(
                        cart_item_id=item.id,
                        product_id=product.id,
                        code="SELLER_NOT_APPROVED",
                        message=f"{farmer.business_name} is not an approved seller",
                    )
                )
            if farmer.status == FarmerStatus.SUSPENDED:
                issues.append(
                    CartValidationIssue(
                        cart_item_id=item.id,
                        product_id=product.id,
                        code="SELLER_SUSPENDED",
                        message=f"{farmer.business_name} is currently suspended",
                    )
                )
            if float(item.quantity) < float(product.minimum_order_quantity):
                issues.append(
                    CartValidationIssue(
                        cart_item_id=item.id,
                        product_id=product.id,
                        code="QUANTITY_TOO_LOW",
                        message=f"Minimum for {product.name} is {product.minimum_order_quantity}",
                    )
                )
            if float(item.quantity) > float(product.available_quantity):
                issues.append(
                    CartValidationIssue(
                        cart_item_id=item.id,
                        product_id=product.id,
                        code="QUANTITY_TOO_HIGH",
                        message=f"Only {product.available_quantity} of {product.name} available",
                    )
                )
            current_price = calculate_unit_price(product, float(item.quantity))
            if current_price != Decimal(str(item.price_snapshot)):
                issues.append(
                    CartValidationIssue(
                        cart_item_id=item.id,
                        product_id=product.id,
                        code="PRICE_CHANGED",
                        message=f"{product.name}: {item.price_snapshot} -> {current_price}",
                    )
                )

        return CartValidationResult(is_valid=len(issues) == 0, issues=issues)
