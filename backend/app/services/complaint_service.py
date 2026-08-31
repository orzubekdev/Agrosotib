"""Buyer complaints about a driver (Phase 13 spec §57) — the `Complaint`
model/schemas existed from an earlier phase but were never wired to a real
service or endpoint; this is the first working implementation."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import ComplaintNotFoundError, OrderNotFoundError
from app.models.buyer import BuyerProfile
from app.models.complaint import Complaint
from app.models.enums import ComplaintStatus
from app.repositories.complaint_repository import ComplaintRepository
from app.repositories.delivery_repository import (
    DeliveryRequestRepository,
    DriverAssignmentRepository,
)
from app.repositories.order_repository import OrderRepository
from app.schemas.complaint import ComplaintUpdate, DriverComplaintCreate


class ComplaintService:
    def __init__(self, db: Session):
        self.db = db
        self.complaints = ComplaintRepository(db)
        self.orders = OrderRepository(db)
        self.delivery_requests = DeliveryRequestRepository(db)
        self.assignments = DriverAssignmentRepository(db)

    def file_driver_complaint(
        self, buyer: BuyerProfile, payload: DriverComplaintCreate
    ) -> Complaint:
        order = self.orders.get_owned_by_buyer(payload.order_id, buyer.id)
        if order is None:
            raise OrderNotFoundError("Order not found")

        against_user_id: uuid.UUID | None = None
        delivery_request = self.delivery_requests.get_by_order(order.id)
        if delivery_request is not None:
            assignment = self.assignments.get_active_by_delivery_request(delivery_request.id)
            if assignment is not None:
                against_user_id = assignment.driver.user_id

        complaint = Complaint(
            order_id=order.id,
            created_by_user_id=buyer.user_id,
            against_user_id=against_user_id,
            category=payload.category,
            reason=payload.category.value,
            description=payload.description,
            status=ComplaintStatus.OPEN,
        )
        self.complaints.create(complaint)
        self.db.commit()
        return complaint

    def list_for_buyer(self, buyer: BuyerProfile) -> list[Complaint]:
        return list(
            self.db.scalars(
                select(Complaint)
                .where(Complaint.created_by_user_id == buyer.user_id)
                .order_by(Complaint.created_at.desc())
            )
        )

    # -- admin ----------------------------------------------------------

    def admin_get(self, complaint_id: uuid.UUID) -> Complaint:
        complaint = self.complaints.get(complaint_id)
        if complaint is None:
            raise ComplaintNotFoundError("Complaint not found")
        return complaint

    def admin_list(
        self, *, status: ComplaintStatus | None, page: int, page_size: int
    ) -> tuple[list[Complaint], int]:
        return self.complaints.list_paginated(status=status, page=page, page_size=page_size)

    def admin_update(self, complaint_id: uuid.UUID, payload: ComplaintUpdate) -> Complaint:
        complaint = self.admin_get(complaint_id)
        if payload.status is not None:
            complaint.status = payload.status
        if payload.admin_note is not None:
            complaint.admin_note = payload.admin_note
        self.db.commit()
        return complaint
