"""Stock-change audit ledger writes (spec §109-110) — a thin helper so every
call site (checkout, the reservation-release worker, farmer quantity edits)
logs the same shape rather than constructing `InventoryTransaction` rows by
hand. Never the source of truth for current stock — `Product.
available_quantity` is, and stays a plain mutable column the caller updates
itself before or after calling this."""

import uuid

from sqlalchemy.orm import Session

from app.models.enums import InventoryTransactionType
from app.models.inventory_transaction import InventoryTransaction


def log_inventory_transaction(
    db: Session,
    *,
    product_id: uuid.UUID,
    type: InventoryTransactionType,
    quantity: float,
    reference_id: uuid.UUID | None = None,
) -> None:
    db.add(
        InventoryTransaction(
            product_id=product_id,
            type=type,
            quantity=quantity,
            reference_id=reference_id,
        )
    )
