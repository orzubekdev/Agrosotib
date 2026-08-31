"""Price recommendation (Phase 19 spec §60-61) — rule-based, using the
inputs actually available in this schema: the product's own current price,
recent category-level selling prices (the "market" anchor), and a demand-
vs-stock ratio (units sold per day recently vs units currently on hand).
Region is folded in implicitly (the category-average query is unscoped —
see the module-level note below); true seasonality is **not** modeled —
a defensible one-off rule can't responsibly claim to know a product's
seasonal curve without multiple years of history this MVP dataset doesn't
have, so it's left out rather than faked. Spec §61 is explicit that this
recommendation is advisory only ("majburiy emas") — nothing in checkout,
farmer product editing, or anywhere else applies it automatically.
"""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import ProductNotFoundError
from app.models.order import Order, OrderItem
from app.models.product import Product
from app.schemas.forecast import PriceRecommendationRead

_LOOKBACK_DAYS = 30
_SCARCE_DAYS_OF_STOCK = 3
_OVERSUPPLY_DAYS_OF_STOCK = 30
_ADJUSTMENT = Decimal("0.10")
_MODEL_NAME = "rule_based_price_intelligence"


class PriceIntelligenceService:
    def __init__(self, db: Session):
        self.db = db

    def recommend(self, product_id) -> PriceRecommendationRead:
        product = self.db.get(Product, product_id)
        if product is None:
            raise ProductNotFoundError("Product not found")

        since = datetime.now(UTC) - timedelta(days=_LOOKBACK_DAYS)
        category_avg = self.db.scalar(
            select(func.avg(OrderItem.unit_price))
            .join(Product, OrderItem.product_id == Product.id)
            .where(Product.category_id == product.category_id, OrderItem.created_at >= since)
        )
        units_sold = (
            self.db.scalar(
                select(func.coalesce(func.sum(OrderItem.quantity), 0))
                .join(Order, OrderItem.order_id == Order.id)
                .where(OrderItem.product_id == product_id, Order.created_at >= since)
            )
            or 0
        )

        own_price = Decimal(str(product.price))
        anchor = (
            (own_price + Decimal(str(category_avg))) / 2 if category_avg is not None else own_price
        )

        daily_sales_rate = Decimal(str(units_sold)) / _LOOKBACK_DAYS
        stock = Decimal(str(product.available_quantity))
        days_of_stock = (stock / daily_sales_rate) if daily_sales_rate > 0 else None

        if days_of_stock is not None and days_of_stock <= _SCARCE_DAYS_OF_STOCK:
            recommended = anchor * (1 + _ADJUSTMENT)
            reasoning = (
                "Bozor ma'lumotlariga ko'ra taxminiy optimal narx: talab yuqori va "
                "zaxira tez tugayapti, shuning uchun narxni biroz oshirish tavsiya etiladi."
            )
        elif days_of_stock is not None and days_of_stock >= _OVERSUPPLY_DAYS_OF_STOCK:
            recommended = anchor * (1 - _ADJUSTMENT)
            reasoning = (
                "Bozor ma'lumotlariga ko'ra taxminiy optimal narx: zaxira talabga "
                "nisbatan ko'p, sotishni tezlashtirish uchun narxni biroz pasaytirish "
                "tavsiya etiladi."
            )
        else:
            recommended = anchor
            reasoning = (
                "Bozor ma'lumotlariga ko'ra taxminiy optimal narx: joriy talab va "
                "zaxira muvozanatda, narxni sezilarli o'zgartirish tavsiya etilmaydi."
            )

        return PriceRecommendationRead(
            product_id=str(product_id),
            recommended_price=float(recommended.quantize(Decimal("1"))),
            current_price=float(own_price),
            reasoning=reasoning,
            model_name=_MODEL_NAME,
        )
