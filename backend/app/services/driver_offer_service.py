"""Driver offer accept/reject (Phase 8 spec §19-25). Accept is the
race-condition-critical path (spec §23): two drivers accepting the same
delivery request at the same instant must not both win. Safety comes from
locking the DeliveryRequest row (`SELECT ... FOR UPDATE`) and re-checking its
status *after* the lock is held — not from checking the offer's own status,
which two concurrent requests could both see as still SENT before either has
committed.
"""

# Deferred annotation evaluation (PEP 563) — see notification_service.py's
# module docstring for why this is needed: one method below returns
# `Page[DriverOffer]` (a Pydantic generic subscripted with a raw
# SQLAlchemy ORM class), and evaluating that annotation eagerly crashes
# under this project's pinned Pydantic version even though it's never used
# as a response_model.
from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import (
    DeliveryAlreadyAssignedError,
    NoActiveVehicleError,
    OfferNotFoundError,
    OfferNotRespondableError,
    VehicleCapacityExceededError,
)
from app.models.delivery import DriverAssignment, DriverOffer
from app.models.driver import DriverProfile
from app.models.driver_cooldown import DriverCooldown
from app.models.enums import (
    AnalyticsActorType,
    AnalyticsEntityType,
    AnalyticsEventType,
    AssignmentType,
    DeliveryRequestStatus,
    DriverOfferStatus,
    DriverStatus,
    NotificationType,
    OrderStatus,
)
from app.repositories.delivery_repository import (
    DeliveryRequestRepository,
    DriverAssignmentRepository,
    DriverOfferRepository,
)
from app.repositories.dispatch_log_repository import DispatchLogRepository
from app.repositories.driver_cooldown_repository import DriverCooldownRepository
from app.repositories.vehicle_repository import VehicleRepository
from app.schemas.delivery import OfferRejectRequest
from app.schemas.pagination import Page
from app.services.analytics_event_service import AnalyticsEventService
from app.services.driver_matching_service import DriverMatchingService
from app.services.event_service import EventService
from app.services.notification_service import NotificationService
from app.services.order_status_service import OrderStatusService


class DriverOfferService:
    def __init__(self, db: Session):
        self.db = db
        self.settings = get_settings()
        self.offers = DriverOfferRepository(db)
        self.delivery_requests = DeliveryRequestRepository(db)
        self.assignments = DriverAssignmentRepository(db)
        self.vehicles = VehicleRepository(db)
        self.cooldowns = DriverCooldownRepository(db)
        self.dispatch_logs = DispatchLogRepository(db)
        self.notifications = NotificationService(db)
        self.order_status = OrderStatusService(db)
        self.analytics = AnalyticsEventService(db)
        self.matching = DriverMatchingService(db)
        self.events = EventService(db)

    def _log(
        self,
        delivery_request_id: uuid.UUID,
        *,
        action: str,
        driver_id: uuid.UUID | None = None,
        price=None,
        reason: str | None = None,
    ) -> None:
        from app.models.dispatch_log import DispatchLog

        self.db.add(
            DispatchLog(
                delivery_request_id=delivery_request_id,
                driver_id=driver_id,
                action=action,
                price=price,
                reason=reason,
            )
        )

    def _get_owned(self, driver: DriverProfile, offer_id: uuid.UUID) -> DriverOffer:
        offer = self.offers.get_owned(offer_id, driver.id)
        if offer is None:
            raise OfferNotFoundError("Offer not found")
        return offer

    def _is_expired(self, offer: DriverOffer) -> bool:
        deadline = offer.sent_at + timedelta(seconds=self.settings.driver_offer_timeout_seconds)
        return datetime.now(UTC) > deadline

    def get(self, driver: DriverProfile, offer_id: uuid.UUID) -> DriverOffer:
        return self._get_owned(driver, offer_id)

    def list_for_driver(
        self,
        driver: DriverProfile,
        *,
        status: DriverOfferStatus | None,
        page: int,
        page_size: int,
    ) -> Page[DriverOffer]:
        items, total = self.offers.list_by_driver_paginated(
            driver.id, status=status, page=page, page_size=page_size
        )
        return Page.of(items, page=page, page_size=page_size, total=total)

    def accept(
        self, driver: DriverProfile, offer_id: uuid.UUID, *, idempotency_key: str | None = None
    ) -> DriverAssignment:
        if idempotency_key:
            existing = self.assignments.get_by_idempotency_key(driver.id, idempotency_key)
            if existing is not None:
                return existing

        offer = self._get_owned(driver, offer_id)
        if offer.status != DriverOfferStatus.SENT:
            raise OfferNotRespondableError(f"Offer is {offer.status}, not SENT")
        if self._is_expired(offer):
            offer.status = DriverOfferStatus.EXPIRED
            offer.responded_at = datetime.now(UTC)
            self.db.commit()
            raise OfferNotRespondableError("Offer has expired")

        # Row-lock the delivery request — the actual race-condition guard.
        # Valid source states are SEARCHING (a pre-Phase-16 edge case, e.g.
        # a batch that somehow never flipped the parent status) and
        # OFFER_SENT (the normal case — offers went out, this delivery is
        # exactly "waiting on a driver response," see enums.py's
        # DeliveryRequestStatus docstring).
        delivery_request = self.delivery_requests.lock(offer.delivery_request_id)
        if delivery_request is None or delivery_request.status not in (
            DeliveryRequestStatus.SEARCHING,
            DeliveryRequestStatus.OFFER_SENT,
        ):
            raise DeliveryAlreadyAssignedError(
                "This delivery has already been assigned to another driver"
            )

        if driver.status != DriverStatus.AVAILABLE:
            raise OfferNotRespondableError("You must be AVAILABLE to accept an offer")

        vehicles = self.vehicles.list_by_driver(driver.id)
        active_vehicle = next(
            (v for v in vehicles if v.is_active and not self.vehicles.has_expired_document(v.id)),
            None,
        )
        if active_vehicle is None:
            raise NoActiveVehicleError("You have no active, document-valid vehicle")
        if float(active_vehicle.capacity_kg) < float(delivery_request.cargo_weight_kg):
            raise VehicleCapacityExceededError(
                "Your vehicle's capacity is too small for this cargo"
            )

        now = datetime.now(UTC)
        offer.status = DriverOfferStatus.ACCEPTED
        offer.responded_at = now

        delivery_request.status = DeliveryRequestStatus.ASSIGNED
        cancelled_offers = self.offers.cancel_other_sent_offers(
            delivery_request.id, except_offer_id=offer.id
        )
        for cancelled in cancelled_offers:
            self.events.emit_driver_event(
                event_type="OFFER_CANCELLED",
                driver_id=cancelled.driver_id,
                payload={"offer_id": str(cancelled.id)},
            )

        assignment = DriverAssignment(
            delivery_request_id=delivery_request.id,
            driver_id=driver.id,
            assignment_type=AssignmentType.DRIVER_ACCEPT,
            idempotency_key=idempotency_key,
            assigned_at=now,
            accepted_at=now,
        )
        self.db.add(assignment)
        self.db.flush()
        self.analytics.track(
            AnalyticsEventType.DRIVER_OFFER_ACCEPTED,
            actor_type=AnalyticsActorType.DRIVER,
            entity_type=AnalyticsEntityType.DRIVER_OFFER,
            user_id=driver.user_id,
            entity_id=offer.id,
        )
        self.analytics.track(
            AnalyticsEventType.DRIVER_ASSIGNED,
            actor_type=AnalyticsActorType.DRIVER,
            entity_type=AnalyticsEntityType.DELIVERY,
            user_id=driver.user_id,
            entity_id=delivery_request.id,
        )

        driver.status = DriverStatus.BUSY

        order = delivery_request.order
        self.order_status.transition(
            order,
            OrderStatus.DRIVER_ASSIGNED,
            changed_by_user_id=driver.user_id,
            # Spec §14 — the buyer-facing realtime payload gets driver name/
            # rating + vehicle type/plate, never phone/address/other PII.
            event_metadata={
                "driver": {"name": driver.user.full_name, "rating": float(driver.rating)},
                "vehicle": {
                    "type": active_vehicle.vehicle_type.value,
                    "plate_number": active_vehicle.plate_number,
                },
            },
        )
        self.notifications.create(
            order.buyer.user_id,
            NotificationType.DRIVER_ASSIGNED,
            "Haydovchi tayinlandi",
            f"{order.order_number} uchun haydovchi topildi",
        )

        self._recompute_acceptance_rate(driver)
        self._log(
            delivery_request.id,
            action="OFFER_ACCEPTED",
            driver_id=driver.id,
            price=delivery_request.total_price,
        )
        self.db.commit()
        self.db.refresh(assignment)
        return assignment

    def reject(
        self, driver: DriverProfile, offer_id: uuid.UUID, payload: OfferRejectRequest
    ) -> DriverOffer:
        offer = self._get_owned(driver, offer_id)
        if offer.status != DriverOfferStatus.SENT:
            raise OfferNotRespondableError(f"Offer is {offer.status}, not SENT")

        now = datetime.now(UTC)
        offer.status = DriverOfferStatus.REJECTED
        offer.rejection_reason = payload.reason
        offer.responded_at = now
        self._recompute_acceptance_rate(driver)

        # Reject-cooldown (spec §27-28) — this driver won't be offered ANY
        # delivery for a while, not just excluded from re-offers on this
        # same request (which already happens via already_offered_driver_ids).
        self.db.add(
            DriverCooldown(
                driver_id=driver.id,
                reason="REJECTED_OFFER",
                started_at=now,
                expires_at=now + timedelta(seconds=self.settings.driver_reject_cooldown_seconds),
            )
        )
        self.analytics.track(
            AnalyticsEventType.DRIVER_OFFER_REJECTED,
            actor_type=AnalyticsActorType.DRIVER,
            entity_type=AnalyticsEntityType.DRIVER_OFFER,
            user_id=driver.user_id,
            entity_id=offer.id,
        )
        self._log(
            offer.delivery_request_id,
            action="OFFER_REJECTED",
            driver_id=driver.id,
            reason=payload.reason.value,
        )
        self.db.commit()

        self._maybe_retry_search(offer.delivery_request_id)
        return offer

    def _recompute_acceptance_rate(self, driver: DriverProfile) -> None:
        """`accepted_offers / respondable_offers * 100` (spec §53) — recomputed
        synchronously after every accept/reject rather than deferred to a
        background job, since the volume per driver is tiny and the
        alternative (stale acceptance_rate between offers) is worse UX for
        ranking (DriverMatchingService reads this same field)."""
        accepted, total = self.offers.acceptance_stats(driver.id)
        driver.acceptance_rate = (accepted / total * 100) if total else 0

    def _maybe_retry_search(self, delivery_request_id: uuid.UUID) -> None:
        """If this rejection emptied the SENT batch and the request hasn't
        been assigned/cancelled out from under it, immediately start a
        fresh matching round instead of waiting for the background sweep —
        better buyer/farmer-facing latency (spec §22/§49)."""
        remaining = [
            o
            for o in self.offers.list_by_delivery_request(delivery_request_id)
            if o.status == DriverOfferStatus.SENT
        ]
        if remaining:
            return
        delivery_request = self.delivery_requests.get(delivery_request_id)
        if delivery_request is None or delivery_request.status not in (
            DeliveryRequestStatus.SEARCHING,
            DeliveryRequestStatus.OFFER_SENT,
        ):
            return
        # The batch is exhausted (no SENT offers left) — back to SEARCHING
        # before the next round, so a round that finds no new candidates
        # leaves the request somewhere `release_stale_delivery_job` (which
        # only scans SEARCHING) can still pick it up (spec §33-35).
        delivery_request.status = DeliveryRequestStatus.SEARCHING
        self.db.commit()
        self.matching.find_and_offer(delivery_request)
