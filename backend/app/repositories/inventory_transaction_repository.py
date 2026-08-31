import uuid

from sqlalchemy import select

from app.models.inventory_transaction import InventoryTransaction
from app.repositories.base import BaseRepository


class InventoryTransactionRepository(BaseRepository[InventoryTransaction]):
    model = InventoryTransaction

    def list_for_product(
        self, product_id: uuid.UUID, *, limit: int = 100
    ) -> list[InventoryTransaction]:
        stmt = (
            select(InventoryTransaction)
            .where(InventoryTransaction.product_id == product_id)
            .order_by(InventoryTransaction.created_at.desc())
            .limit(limit)
        )
        return list(self.db.scalars(stmt))
