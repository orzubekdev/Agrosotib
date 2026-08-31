"""Stock reservation release (Phase 12 spec §36-38) — a checkout holds
inventory by decrementing `available_quantity` immediately and recording a
StockReservation; if payment never completes within
STOCK_RESERVATION_MINUTES, this worker puts the quantity back. The order
itself is left exactly where it is (spec §43: "Stock: RESERVED qolishi
mumkin... Timeout worker reservationni release qiladi" — only the stock
moves, not the order's status)."""

from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy.orm import Session

from app.models.enums import InventoryTransactionType, ProductStatus, StockReservationStatus
from app.repositories.stock_reservation_repository import StockReservationRepository
from app.services.inventory_transaction_service import log_inventory_transaction
from app.services.stock_alert_service import StockAlertService


def release_expired_reservations(db: Session, *, batch_size: int = 200) -> int:
    reservations = StockReservationRepository(db).list_expired_still_reserved(
        now=datetime.now(UTC), limit=batch_size
    )
    stock_alerts = StockAlertService(db)
    released = 0

    for reservation in reservations:
        product = reservation.product
        if product is None:
            reservation.status = StockReservationStatus.RELEASED
            continue

        was_out_of_stock = product.status == ProductStatus.OUT_OF_STOCK
        product.available_quantity = Decimal(str(product.available_quantity)) + Decimal(
            str(reservation.quantity)
        )
        if was_out_of_stock and product.available_quantity > 0:
            product.status = ProductStatus.ACTIVE
            stock_alerts.notify_back_in_stock(product.id, product.name)

        log_inventory_transaction(
            db,
            product_id=product.id,
            type=InventoryTransactionType.RELEASE,
            quantity=float(reservation.quantity),
            reference_id=reservation.order_item_id,
        )
        reservation.status = StockReservationStatus.RELEASED
        released += 1

    db.commit()
    return released
