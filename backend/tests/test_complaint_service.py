"""Buyer complaints about a driver (Phase 13 spec §57) — first working
implementation; the `Complaint` model/schema existed as scaffolding only
before this phase. DB required."""

import pytest

from app.core.exceptions import ComplaintNotFoundError, OrderNotFoundError
from app.models.enums import ComplaintCategory, ComplaintStatus, DeliveryRequestStatus
from app.schemas.complaint import ComplaintUpdate, DriverComplaintCreate
from app.services.complaint_service import ComplaintService
from tests.factories import (
    make_address,
    make_available_driver,
    make_buyer,
    make_delivery_request,
    make_driver_assignment,
    make_farmer,
    make_order,
)


def test_filing_a_complaint_resolves_the_currently_assigned_driver(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    pickup = make_address(db)
    order = make_order(db, buyer, farmer, pickup)
    delivery_request = make_delivery_request(db, order, status=DeliveryRequestStatus.ASSIGNED)
    driver = make_available_driver(db)
    make_driver_assignment(db, delivery_request, driver)

    complaint = ComplaintService(db).file_driver_complaint(
        buyer,
        DriverComplaintCreate(
            order_id=order.id, category=ComplaintCategory.LATE, description="Kech qoldi"
        ),
    )

    assert complaint.created_by_user_id == buyer.user_id
    assert complaint.against_user_id == driver.user_id
    assert complaint.category == ComplaintCategory.LATE
    assert complaint.status == ComplaintStatus.OPEN


def test_filing_a_complaint_with_no_driver_assigned_leaves_against_user_id_none(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    pickup = make_address(db)
    order = make_order(db, buyer, farmer, pickup)

    complaint = ComplaintService(db).file_driver_complaint(
        buyer, DriverComplaintCreate(order_id=order.id, category=ComplaintCategory.OTHER)
    )

    assert complaint.against_user_id is None


def test_buyer_cannot_file_a_complaint_on_someone_elses_order(db):
    buyer = make_buyer(db)
    other_buyer = make_buyer(db)
    farmer = make_farmer(db)
    pickup = make_address(db)
    order = make_order(db, other_buyer, farmer, pickup)

    with pytest.raises(OrderNotFoundError):
        ComplaintService(db).file_driver_complaint(
            buyer,
            DriverComplaintCreate(order_id=order.id, category=ComplaintCategory.RUDE_BEHAVIOR),
        )


def test_list_for_buyer_only_returns_their_own_complaints(db):
    buyer = make_buyer(db)
    other_buyer = make_buyer(db)
    farmer = make_farmer(db)
    pickup = make_address(db)
    order = make_order(db, buyer, farmer, pickup)
    other_order = make_order(db, other_buyer, farmer, pickup)
    service = ComplaintService(db)
    service.file_driver_complaint(
        buyer, DriverComplaintCreate(order_id=order.id, category=ComplaintCategory.DAMAGE)
    )
    service.file_driver_complaint(
        other_buyer,
        DriverComplaintCreate(order_id=other_order.id, category=ComplaintCategory.WRONG_DELIVERY),
    )

    results = service.list_for_buyer(buyer)

    assert len(results) == 1
    assert results[0].created_by_user_id == buyer.user_id


def test_admin_can_update_status_and_note(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    pickup = make_address(db)
    order = make_order(db, buyer, farmer, pickup)
    complaint = ComplaintService(db).file_driver_complaint(
        buyer, DriverComplaintCreate(order_id=order.id, category=ComplaintCategory.OTHER)
    )

    updated = ComplaintService(db).admin_update(
        complaint.id, ComplaintUpdate(status=ComplaintStatus.RESOLVED, admin_note="Ko'rib chiqildi")
    )

    assert updated.status == ComplaintStatus.RESOLVED
    assert updated.admin_note == "Ko'rib chiqildi"


def test_admin_get_unknown_complaint_raises(db):
    import uuid

    with pytest.raises(ComplaintNotFoundError):
        ComplaintService(db).admin_get(uuid.uuid4())


def test_admin_list_filters_by_status(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    pickup = make_address(db)
    order = make_order(db, buyer, farmer, pickup)
    service = ComplaintService(db)
    open_complaint = service.file_driver_complaint(
        buyer, DriverComplaintCreate(order_id=order.id, category=ComplaintCategory.OTHER)
    )
    resolved_complaint = service.file_driver_complaint(
        buyer, DriverComplaintCreate(order_id=order.id, category=ComplaintCategory.LATE)
    )
    service.admin_update(resolved_complaint.id, ComplaintUpdate(status=ComplaintStatus.RESOLVED))

    items, total = service.admin_list(status=ComplaintStatus.OPEN, page=1, page_size=20)

    assert total == 1
    assert items[0].id == open_complaint.id
