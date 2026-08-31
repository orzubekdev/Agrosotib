import uuid

from sqlalchemy import select

from app.models.product_stock_alert import ProductStockAlert
from app.repositories.base import BaseRepository


class ProductStockAlertRepository(BaseRepository[ProductStockAlert]):
    model = ProductStockAlert

    def get(self, buyer_id: uuid.UUID, product_id: uuid.UUID) -> ProductStockAlert | None:
        return self.db.scalars(
            select(ProductStockAlert).where(
                ProductStockAlert.buyer_id == buyer_id, ProductStockAlert.product_id == product_id
            )
        ).first()

    def list_by_buyer(self, buyer_id: uuid.UUID) -> list[ProductStockAlert]:
        return list(
            self.db.scalars(
                select(ProductStockAlert)
                .where(ProductStockAlert.buyer_id == buyer_id)
                .order_by(ProductStockAlert.created_at.desc())
            )
        )

    def list_pending_for_product(self, product_id: uuid.UUID) -> list[ProductStockAlert]:
        """Subscribers not yet notified of the current in-stock streak
        (`notified_at IS NULL`) — reset back to NULL whenever the product
        goes out of stock again, so the same alert fires on every future
        restock (see StockAlertService)."""
        return list(
            self.db.scalars(
                select(ProductStockAlert).where(
                    ProductStockAlert.product_id == product_id,
                    ProductStockAlert.notified_at.is_(None),
                )
            )
        )

    def clear_notified_for_product(self, product_id: uuid.UUID) -> None:
        for alert in self.db.scalars(
            select(ProductStockAlert).where(ProductStockAlert.product_id == product_id)
        ):
            alert.notified_at = None
