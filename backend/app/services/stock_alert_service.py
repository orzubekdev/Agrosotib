""""Notify me" back-in-stock subscriptions (Phase 12 spec §52-53)."""

import uuid
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.core.exceptions import ProductNotFoundError, StockAlertNotFoundError
from app.models.buyer import BuyerProfile
from app.models.enums import NotificationType
from app.models.product_stock_alert import ProductStockAlert
from app.repositories.product_repository import ProductRepository
from app.repositories.product_stock_alert_repository import ProductStockAlertRepository
from app.services.notification_service import NotificationService


class StockAlertService:
    def __init__(self, db: Session):
        self.db = db
        self.alerts = ProductStockAlertRepository(db)
        self.products = ProductRepository(db)
        self.notifications = NotificationService(db)

    def subscribe(self, buyer: BuyerProfile, product_id: uuid.UUID) -> ProductStockAlert:
        if self.products.get(product_id) is None:
            raise ProductNotFoundError("Product not found")
        existing = self.alerts.get(buyer.id, product_id)
        if existing is not None:
            return existing
        alert = self.alerts.create(ProductStockAlert(buyer_id=buyer.id, product_id=product_id))
        self.db.commit()
        return alert

    def unsubscribe(self, buyer: BuyerProfile, product_id: uuid.UUID) -> None:
        existing = self.alerts.get(buyer.id, product_id)
        if existing is None:
            raise StockAlertNotFoundError("No stock alert subscription for this product")
        self.alerts.delete(existing)
        self.db.commit()

    def list_for_buyer(self, buyer: BuyerProfile) -> list[ProductStockAlert]:
        return self.alerts.list_by_buyer(buyer.id)

    def notify_back_in_stock(self, product_id: uuid.UUID, product_name: str) -> None:
        """Called whenever a product's quantity crosses from 0 back to
        positive (ProductService._apply_quantity_change /
        OrderService._restock) — fans out PRODUCT_BACK_IN_STOCK to every
        subscriber who hasn't already been notified this in-stock streak."""
        now = datetime.now(UTC)
        for alert in self.alerts.list_pending_for_product(product_id):
            self.notifications.create(
                alert.buyer.user_id,
                NotificationType.PRODUCT_BACK_IN_STOCK,
                "Mahsulot qayta stockga tushdi",
                f"{product_name} qayta sotuvda mavjud",
                data={"product_id": str(product_id)},
            )
            alert.notified_at = now

    def reset_notified_on_out_of_stock(self, product_id: uuid.UUID) -> None:
        """A product going back to 0 clears every subscriber's `notified_at`
        so the *next* restock notifies them again instead of staying silent
        forever after the first one."""
        self.alerts.clear_notified_for_product(product_id)
