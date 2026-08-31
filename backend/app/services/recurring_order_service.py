"""Recurring/standing-order architecture (spec §89-91) — CRUD only this
phase; no scheduler reads `next_run_at` to actually place an order yet
(explicitly "MVP: architecture tayyor", not a working auto-order feature —
see the model docstring)."""

import uuid

from sqlalchemy.orm import Session

from app.core.exceptions import (
    AddressNotFoundError,
    ForbiddenError,
    ProductNotFoundError,
    RecurringOrderNotFoundError,
)
from app.models.buyer import BuyerProfile
from app.models.enums import ProductStatus
from app.models.recurring_order import RecurringOrder
from app.repositories.address_repository import AddressRepository
from app.repositories.product_repository import ProductRepository
from app.repositories.recurring_order_repository import RecurringOrderRepository
from app.schemas.recurring_order import RecurringOrderCreate, RecurringOrderUpdate


class RecurringOrderService:
    def __init__(self, db: Session):
        self.db = db
        self.recurring_orders = RecurringOrderRepository(db)
        self.products = ProductRepository(db)
        self.addresses = AddressRepository(db)

    def create(self, buyer: BuyerProfile, payload: RecurringOrderCreate) -> RecurringOrder:
        product = self.products.get(payload.product_id)
        if product is None or product.status != ProductStatus.ACTIVE:
            raise ProductNotFoundError("Product not found")
        if payload.delivery_address_id is not None:
            address = self.addresses.get(payload.delivery_address_id)
            if address is None or address.user_id != buyer.user_id:
                raise AddressNotFoundError("Address not found")

        recurring_order = RecurringOrder(
            buyer_id=buyer.id,
            product_id=product.id,
            quantity=payload.quantity,
            delivery_address_id=payload.delivery_address_id,
            frequency=payload.frequency,
            schedule_day=payload.schedule_day,
        )
        self.db.add(recurring_order)
        self.db.commit()
        return recurring_order

    def _get_owned(self, buyer: BuyerProfile, recurring_order_id: uuid.UUID) -> RecurringOrder:
        recurring_order = self.recurring_orders.get(recurring_order_id)
        if recurring_order is None:
            raise RecurringOrderNotFoundError("Recurring order not found")
        if recurring_order.buyer_id != buyer.id:
            raise ForbiddenError("You do not have access to this recurring order")
        return recurring_order

    def get(self, buyer: BuyerProfile, recurring_order_id: uuid.UUID) -> RecurringOrder:
        return self._get_owned(buyer, recurring_order_id)

    def list_for_buyer(
        self, buyer: BuyerProfile, *, page: int, page_size: int
    ) -> tuple[list[RecurringOrder], int]:
        return self.recurring_orders.list_for_buyer_paginated(
            buyer.id, page=page, page_size=page_size
        )

    def update(
        self, buyer: BuyerProfile, recurring_order_id: uuid.UUID, payload: RecurringOrderUpdate
    ) -> RecurringOrder:
        recurring_order = self._get_owned(buyer, recurring_order_id)
        if payload.status is not None:
            recurring_order.status = payload.status
        if payload.quantity is not None:
            recurring_order.quantity = payload.quantity
        self.db.commit()
        return recurring_order
