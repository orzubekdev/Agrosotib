"""Driver assignment lifecycle: arrived -> pickup -> start -> complete, plus
driver-initiated cancellation/reassignment and admin delivery monitoring
(Phase 8 spec §28-32, §51, §55).
"""

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import (
    DeliveryAssignmentNotFoundError,
    DeliveryCodeAttemptsExceededError,
    DeliveryRequestNotFoundError,
    DriverNotFoundError,
    DriverReassignmentNotPossibleError,
    ForbiddenError,
    InvalidDeliveryCodeError,
    InvalidDeliveryTransitionError,
    ReassignReasonRequiredError,
)
from app.models.admin_action import AdminAction
from app.models.delivery import DeliveryRequest, DriverAssignment
from app.models.dispatch_log import DispatchLog
from app.models.driver import DriverProfile
from app.models.driver_cooldown import DriverCooldown
from app.models.enums import (
    AnalyticsActorType,
    AnalyticsEntityType,
    AnalyticsEventType,
    AssignmentType,
    DeliveryRequestStatus,
    DriverCancellationReason,
    DriverStatus,
    LedgerTransactionType,
    NotificationType,
    OrderStatus,
    TransactionType,
    WalletOwnerType,
)
from app.models.payment import Transaction
from app.models.user import User
from app.repositories.delivery_repository import (
    DeliveryRequestRepository,
    DriverAssignmentRepository,
    DriverOfferRepository,
)
from app.repositories.dispatch_log_repository import DispatchLogRepository
from app.repositories.driver_repository import DriverProfileRepository
from app.repositories.vehicle_repository import VehicleRepository
from app.schemas.delivery import DriverCancelDeliveryRequest
from app.services.analytics_event_service import AnalyticsEventService
from app.services.commission_service import driver_payout_split_detailed
from app.services.driver_matching_service import DriverMatchingService
from app.services.image_validation import validate_image
from app.services.ledger_service import LedgerService, account_for
from app.services.notification_service import NotificationService
from app.services.order_status_service import OrderStatusService
from app.services.storage_backends import get_storage_backend
from app.services.wallet_service import WalletService

_REASSIGNABLE = (
    DeliveryRequestStatus.SEARCHING,
    DeliveryRequestStatus.OFFER_SENT,
    DeliveryRequestStatus.ASSIGNED,
    DeliveryRequestStatus.DRIVER_ARRIVED,
)


def _hash_code(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()


class DeliveryService:
    def __init__(self, db: Session):
        self.db = db
        self.settings = get_settings()
        self.delivery_requests = DeliveryRequestRepository(db)
        self.assignments = DriverAssignmentRepository(db)
        self.offers = DriverOfferRepository(db)
        self.dispatch_logs = DispatchLogRepository(db)
        self.drivers = DriverProfileRepository(db)
        self.vehicles = VehicleRepository(db)
        self.notifications = NotificationService(db)
        self.order_status = OrderStatusService(db)
        self.matching = DriverMatchingService(db)
        self.ledger = LedgerService(db)
        self.wallets = WalletService(db)
        self.analytics = AnalyticsEventService(db)

    # -- lookups ------------------------------------------------------------

    def get_current_for_driver(self, driver: DriverProfile) -> DriverAssignment | None:
        return self.assignments.get_active_by_driver(driver.id)

    _TRACKABLE_STATUSES = frozenset(
        {
            DeliveryRequestStatus.ASSIGNED,
            DeliveryRequestStatus.DRIVER_ARRIVED,
            DeliveryRequestStatus.PICKED_UP,
            DeliveryRequestStatus.IN_TRANSIT,
        }
    )

    def get_active_assignment_for_order(self, order_id: uuid.UUID) -> DriverAssignment | None:
        """Buyer tracking (spec §45-46) — only returns an assignment while
        the delivery is actually in progress; None once DELIVERED/CANCELLED
        closes the tracking window."""
        delivery_request = self.delivery_requests.get_by_order(order_id)
        if delivery_request is None or delivery_request.status not in self._TRACKABLE_STATUSES:
            return None
        return self.assignments.get_active_by_delivery_request(delivery_request.id)

    def get_delivery_request_for_order(self, order_id: uuid.UUID) -> DeliveryRequest | None:
        """Buyer-facing price-breakdown read (spec §95) — returns whatever
        breakdown currently exists on the request at any status (unlike
        `get_active_assignment_for_order`, which only returns data while
        the delivery is actively in progress; a price is meaningful to
        show even before a driver is found, or after delivery/cancellation)."""
        return self.delivery_requests.get_by_order(order_id)

    def _get_delivery_request(self, delivery_request_id: uuid.UUID) -> DeliveryRequest:
        delivery_request = self.delivery_requests.get(delivery_request_id)
        if delivery_request is None:
            raise DeliveryRequestNotFoundError("Delivery not found")
        return delivery_request

    def _get_owned_active_assignment(
        self, driver: DriverProfile, delivery_request_id: uuid.UUID
    ) -> tuple[DeliveryRequest, DriverAssignment]:
        delivery_request = self._get_delivery_request(delivery_request_id)
        assignment = self.assignments.get_active_by_delivery_request(delivery_request_id)
        if assignment is None:
            raise DeliveryAssignmentNotFoundError("No active assignment for this delivery")
        if assignment.driver_id != driver.id:
            raise ForbiddenError("You are not assigned to this delivery")
        return delivery_request, assignment

    # -- lifecycle ------------------------------------------------------------

    def mark_arrived(
        self, driver: DriverProfile, delivery_request_id: uuid.UUID
    ) -> DriverAssignment:
        delivery_request, assignment = self._get_owned_active_assignment(
            driver, delivery_request_id
        )
        if delivery_request.status != DeliveryRequestStatus.ASSIGNED:
            raise InvalidDeliveryTransitionError(
                f"Cannot mark arrived from {delivery_request.status}"
            )

        now = datetime.now(UTC)
        delivery_request.status = DeliveryRequestStatus.DRIVER_ARRIVED
        assignment.arrived_at = now

        order = delivery_request.order
        self.order_status.transition(
            order, OrderStatus.DRIVER_ARRIVED, changed_by_user_id=driver.user_id
        )
        self.notifications.create(
            order.buyer.user_id,
            NotificationType.DRIVER_ARRIVED,
            "Haydovchi yetib keldi",
            f"{order.order_number} uchun haydovchi olib ketish nuqtasiga yetdi",
        )
        self.db.commit()
        return assignment

    def mark_picked_up(
        self, driver: DriverProfile, delivery_request_id: uuid.UUID
    ) -> DriverAssignment:
        delivery_request, assignment = self._get_owned_active_assignment(
            driver, delivery_request_id
        )
        if delivery_request.status != DeliveryRequestStatus.DRIVER_ARRIVED:
            raise InvalidDeliveryTransitionError(
                f"Cannot mark picked up from {delivery_request.status}"
            )

        now = datetime.now(UTC)
        delivery_request.status = DeliveryRequestStatus.PICKED_UP
        assignment.picked_up_at = now
        self.analytics.track(
            AnalyticsEventType.PICKUP_COMPLETED,
            actor_type=AnalyticsActorType.DRIVER,
            entity_type=AnalyticsEntityType.DELIVERY,
            user_id=driver.user_id,
            entity_id=delivery_request.id,
        )

        order = delivery_request.order
        self.order_status.transition(
            order, OrderStatus.PICKED_UP, changed_by_user_id=driver.user_id
        )
        self.notifications.create(
            order.buyer.user_id,
            NotificationType.ORDER_PICKED_UP,
            "Yuk olindi",
            f"{order.order_number} haydovchi tomonidan olindi",
        )
        self.db.commit()
        return assignment

    def start_transit(
        self, driver: DriverProfile, delivery_request_id: uuid.UUID
    ) -> DriverAssignment:
        delivery_request, assignment = self._get_owned_active_assignment(
            driver, delivery_request_id
        )
        if delivery_request.status != DeliveryRequestStatus.PICKED_UP:
            raise InvalidDeliveryTransitionError(
                f"Cannot start transit from {delivery_request.status}"
            )

        now = datetime.now(UTC)
        delivery_request.status = DeliveryRequestStatus.IN_TRANSIT
        assignment.started_at = now

        # Generate the delivery-completion code now — buyer needs it before
        # the driver arrives to hand it over (spec §33-34). Only the hash is
        # persisted; the plaintext is sent once, in this notification.
        code = "".join(
            secrets.choice("0123456789") for _ in range(self.settings.delivery_code_length)
        )
        delivery_request.delivery_code_hash = _hash_code(code)
        delivery_request.delivery_code_expires_at = now + timedelta(
            minutes=self.settings.delivery_code_expire_minutes
        )
        delivery_request.delivery_code_attempts = 0

        order = delivery_request.order
        self.order_status.transition(
            order, OrderStatus.IN_TRANSIT, changed_by_user_id=driver.user_id
        )
        self.notifications.create(
            order.buyer.user_id,
            NotificationType.ORDER_IN_TRANSIT,
            "Buyurtma yo'lda",
            f"{order.order_number} sizga qarab yo'lga chiqdi. Yetkazib berish kodi: {code}",
            data={"delivery_code": code},
        )
        self.db.commit()
        return assignment

    def upload_proof(
        self,
        driver: DriverProfile,
        delivery_request_id: uuid.UUID,
        *,
        kind: str,
        content_type: str,
        content: bytes,
    ) -> DriverAssignment:
        """Optional proof-of-delivery (spec §75) — a photo of the delivered
        cargo or the buyer's signature, uploaded through the same
        magic-byte-checked image pipeline as product images
        (`image_validation.validate_image`). `kind` is "photo" or
        "signature"; anything else is a caller bug, not a user-facing
        error, so it's asserted rather than wrapped in a domain
        exception."""
        assert kind in ("photo", "signature")
        _delivery_request, assignment = self._get_owned_active_assignment(
            driver, delivery_request_id
        )
        extension = validate_image(
            content_type=content_type,
            content=content,
            max_bytes=self.settings.max_image_size_bytes,
        )
        url = get_storage_backend().save(content, extension)
        if kind == "photo":
            assignment.proof_photo_url = url
        else:
            assignment.proof_signature_url = url
        self.db.commit()
        return assignment

    def complete(
        self, driver: DriverProfile, delivery_request_id: uuid.UUID, *, delivery_code: str
    ) -> DriverAssignment:
        delivery_request, assignment = self._get_owned_active_assignment(
            driver, delivery_request_id
        )
        if delivery_request.status != DeliveryRequestStatus.IN_TRANSIT:
            raise InvalidDeliveryTransitionError(f"Cannot complete from {delivery_request.status}")

        if delivery_request.delivery_code_attempts >= self.settings.delivery_code_max_attempts:
            raise DeliveryCodeAttemptsExceededError("Too many incorrect code attempts")
        if (
            delivery_request.delivery_code_expires_at is not None
            and datetime.now(UTC) > delivery_request.delivery_code_expires_at
        ):
            raise InvalidDeliveryCodeError("Delivery code has expired")

        if _hash_code(delivery_code) != delivery_request.delivery_code_hash:
            delivery_request.delivery_code_attempts += 1
            self.db.commit()
            raise InvalidDeliveryCodeError("Incorrect delivery code")

        now = datetime.now(UTC)
        delivery_request.status = DeliveryRequestStatus.DELIVERED
        assignment.completed_at = now
        self.analytics.track(
            AnalyticsEventType.DELIVERY_COMPLETED,
            actor_type=AnalyticsActorType.DRIVER,
            entity_type=AnalyticsEntityType.DELIVERY,
            user_id=driver.user_id,
            entity_id=delivery_request.id,
        )

        order = delivery_request.order
        self.order_status.transition(
            order, OrderStatus.DELIVERED, changed_by_user_id=driver.user_id
        )

        # Phase 7-9 legacy ledger — unchanged, full delivery fee (see
        # Transaction model docstring for why this table is left as-is).
        if delivery_request.total_price:
            self.db.add(
                Transaction(
                    order_id=order.id,
                    user_id=driver.user_id,
                    type=TransactionType.DRIVER_PAYOUT,
                    amount=Decimal(str(delivery_request.total_price)),
                    currency=delivery_request.currency,
                    description=f"Driver payout for {order.order_number}",
                )
            )

        # Phase 10 double-entry ledger + wallet — the driver keeps
        # DRIVER_PAYOUT_PERCENTAGE of the delivery fee; the rest is the
        # platform's delivery-leg margin (spec §29).
        driver_share, platform_margin = (Decimal("0"), Decimal("0"))
        if delivery_request.total_price:
            payout = driver_payout_split_detailed(
                Decimal(str(delivery_request.total_price)),
                Decimal(str(delivery_request.demand_fee or 0)),
            )
            driver_share, platform_margin = payout.driver_share, payout.platform_margin
            driver_entry = self.ledger.record(
                type=LedgerTransactionType.DRIVER_EARNING,
                reference_type="order",
                reference_id=order.id,
                from_account=account_for("PLATFORM"),
                to_account=account_for("DRIVER", driver.id),
                amount=driver_share,
                currency=delivery_request.currency,
                metadata={"delivery_request_id": str(delivery_request.id)},
            )
            self.wallets.credit_pending(
                WalletOwnerType.DRIVER,
                driver.id,
                driver_share,
                financial_transaction_id=driver_entry.id,
                description=f"Pending earning for {order.order_number}",
            )
            self.notifications.create(
                driver.user_id,
                NotificationType.EARNING_CREATED,
                "Daromad kutilmoqda",
                f"{order.order_number}: {driver_share} {delivery_request.currency} daromad",
                data={"order_id": str(order.id)},
            )
            if platform_margin > 0:
                margin_entry = self.ledger.record(
                    type=LedgerTransactionType.PLATFORM_COMMISSION,
                    reference_type="order",
                    reference_id=order.id,
                    from_account=account_for("PLATFORM"),
                    to_account=account_for("PLATFORM"),
                    amount=platform_margin,
                    currency=delivery_request.currency,
                    metadata={"leg": "delivery"},
                )
                self.wallets.credit_available(
                    WalletOwnerType.PLATFORM,
                    None,
                    platform_margin,
                    financial_transaction_id=margin_entry.id,
                    description=f"Delivery margin for {order.order_number}",
                )

        self.order_status.transition(
            order, OrderStatus.COMPLETED, changed_by_user_id=driver.user_id
        )
        if driver_share > 0:
            self.wallets.move_pending_to_available(
                WalletOwnerType.DRIVER,
                driver.id,
                driver_share,
                description=f"Earning released for {order.order_number}",
            )
        self.order_status.recompute_group_status(order.order_group)

        driver.status = DriverStatus.AVAILABLE
        driver.total_deliveries += 1

        self.notifications.create(
            order.buyer.user_id,
            NotificationType.ORDER_DELIVERED,
            "Yetkazildi",
            f"{order.order_number} muvaffaqiyatli yetkazildi",
        )
        self.db.commit()
        return assignment

    def cancel(
        self,
        driver: DriverProfile,
        delivery_request_id: uuid.UUID,
        payload: DriverCancelDeliveryRequest,
    ) -> None:
        delivery_request, assignment = self._get_owned_active_assignment(
            driver, delivery_request_id
        )
        if delivery_request.status not in (
            DeliveryRequestStatus.ASSIGNED,
            DeliveryRequestStatus.DRIVER_ARRIVED,
        ):
            raise InvalidDeliveryTransitionError(
                f"Cannot cancel a delivery already {delivery_request.status}"
            )

        now = datetime.now(UTC)
        assignment.cancelled_at = now
        assignment.cancellation_reason = payload.reason
        delivery_request.status = DeliveryRequestStatus.SEARCHING
        driver.status = DriverStatus.AVAILABLE

        order = delivery_request.order
        self.order_status.transition(
            order,
            OrderStatus.DRIVER_SEARCHING,
            changed_by_user_id=driver.user_id,
            note="Driver cancelled",
        )
        self.notifications.create(
            order.buyer.user_id,
            NotificationType.DRIVER_SEARCHING,
            "Haydovchi qidirilmoqda",
            f"{order.order_number} uchun yangi haydovchi qidirilmoqda",
        )
        self._maybe_penalize_cancellation(driver, now)
        self.db.commit()

        self.matching.find_and_offer(delivery_request)

    def _maybe_penalize_cancellation(self, driver: DriverProfile, now: datetime) -> None:
        """Spec §76-77 — repeated post-accept cancellation gets the same
        cooldown treatment `driver_reject_cooldown_seconds` already gives a
        driver who rejects too many offers (a genuine gap before this
        phase: cancelling *after* accepting had no consequence at all)."""
        window_start = now - timedelta(hours=self.settings.driver_cancellation_penalty_window_hours)
        recent_cancellations = self.assignments.count_cancelled_by_driver(
            driver.id, since=window_start
        )
        if recent_cancellations < self.settings.driver_cancellation_penalty_threshold:
            return
        self.db.add(
            DriverCooldown(
                driver_id=driver.id,
                reason="REPEATED_CANCELLATION",
                started_at=now,
                expires_at=now
                + timedelta(seconds=self.settings.driver_cancellation_cooldown_seconds),
            )
        )

    # -- admin ------------------------------------------------------------

    def admin_list_deliveries(
        self, *, status: DeliveryRequestStatus | None, page: int, page_size: int
    ) -> tuple[list[DeliveryRequest], int]:
        return self.delivery_requests.list_paginated(status=status, page=page, page_size=page_size)

    def admin_list_driver_deliveries(
        self, driver_id: uuid.UUID, *, page: int, page_size: int
    ) -> tuple[list[DriverAssignment], int]:
        return self.assignments.list_by_driver_paginated(driver_id, page=page, page_size=page_size)

    def admin_candidate_drivers(
        self, delivery_request_id: uuid.UUID
    ) -> list[tuple[DriverProfile, float]]:
        """Phase 11 spec §24's "Search drivers" step — same eligibility
        rules `DriverMatchingService.find_and_offer` uses (excludes the
        currently-assigned driver), returned as a flat shortlist for the
        admin to pick from directly rather than an auto-offer batch."""
        delivery_request = self._get_delivery_request(delivery_request_id)
        order = delivery_request.order
        pickup = order.pickup_address
        if pickup is None:
            return []

        current = self.assignments.get_active_by_delivery_request(delivery_request_id)
        exclude_ids = [current.driver_id] if current else []

        candidates: list[tuple[DriverProfile, float]] = []
        for radius_km in self.settings.driver_search_radii_km:
            rows = self.drivers.find_eligible_nearby(
                lat=float(pickup.latitude),
                lng=float(pickup.longitude),
                radius_km=radius_km,
                cargo_weight_kg=float(delivery_request.cargo_weight_kg),
                vehicle_type_required=delivery_request.vehicle_type_required,
                exclude_driver_ids=exclude_ids,
            )
            candidates = [
                (driver, distance)
                for driver, vehicle, distance in rows
                if not self.vehicles.has_expired_document(vehicle.id)
            ]
            if candidates:
                break
        return candidates

    def admin_reassign(
        self,
        admin_user: User,
        delivery_request_id: uuid.UUID,
        new_driver_id: uuid.UUID,
        *,
        reason: str | None,
    ) -> DriverAssignment:
        """Phase 11 spec §24, Phase 19 spec §26 — unassign the current
        driver (if any), cancel any outstanding offers, and force-assign
        `new_driver_id` directly (no offer/accept round-trip — an admin
        override, not a dispatch). Both the outgoing and incoming driver
        get notified, and the action is audited. `reason` is required
        (spec §26: "Reason: required") — previously accepted but never
        enforced."""
        if not reason or not reason.strip():
            raise ReassignReasonRequiredError("A reason is required to reassign a delivery")
        delivery_request = self._get_delivery_request(delivery_request_id)
        if delivery_request.status not in _REASSIGNABLE:
            raise DriverReassignmentNotPossibleError(
                f"Cannot reassign a delivery already {delivery_request.status}"
            )

        new_driver = self.drivers.get(new_driver_id)
        if new_driver is None:
            raise DriverNotFoundError("Driver not found")

        now = datetime.now(UTC)
        current = self.assignments.get_active_by_delivery_request(delivery_request_id)
        old_driver = None
        if current is not None:
            old_driver = current.driver
            current.cancelled_at = now
            current.cancellation_reason = DriverCancellationReason.OTHER
            if old_driver.status in (DriverStatus.BUSY, DriverStatus.ON_DELIVERY):
                old_driver.status = DriverStatus.AVAILABLE

        self.offers.cancel_all_sent_offers(delivery_request_id)

        assignment = DriverAssignment(
            delivery_request_id=delivery_request_id,
            driver_id=new_driver.id,
            assignment_type=AssignmentType.REASSIGNMENT,
            assigned_at=now,
            accepted_at=now,
        )
        self.db.add(assignment)
        new_driver.status = DriverStatus.BUSY
        delivery_request.status = DeliveryRequestStatus.ASSIGNED

        order = delivery_request.order
        # The order state machine has no direct DRIVER_ARRIVED/DRIVER_ASSIGNED
        # -> DRIVER_ASSIGNED edge (no self-loops, no backward transitions) —
        # mirrors the driver-initiated cancel() path: reset to
        # DRIVER_SEARCHING first (skipped if that's already where it is,
        # i.e. nobody was assigned yet), then forward to DRIVER_ASSIGNED.
        if order.status != OrderStatus.DRIVER_SEARCHING:
            self.order_status.transition(
                order,
                OrderStatus.DRIVER_SEARCHING,
                changed_by_user_id=admin_user.id,
                note="Reassigned by admin (unassigning previous driver)",
            )
        self.order_status.transition(
            order,
            OrderStatus.DRIVER_ASSIGNED,
            changed_by_user_id=admin_user.id,
            note="Reassigned by admin",
        )

        if old_driver is not None:
            self.notifications.create(
                old_driver.user_id,
                NotificationType.JOB_CANCELLED,
                "Tayinlov bekor qilindi",
                f"{order.order_number} — admin tomonidan boshqa haydovchiga qayta tayinlandi",
            )
        self.notifications.create(
            new_driver.user_id,
            NotificationType.NEW_DRIVER_JOB,
            "Yangi topshiriq",
            f"Admin tomonidan {order.order_number} buyurtmasiga tayinlandingiz",
        )
        self.notifications.create(
            order.buyer.user_id,
            NotificationType.DRIVER_ASSIGNED,
            "Haydovchi almashtirildi",
            f"{order.order_number} uchun yangi haydovchi tayinlandi",
        )

        self.db.add(
            AdminAction(
                admin_user_id=admin_user.id,
                action="DELIVERY_DRIVER_REASSIGNED",
                entity_type="delivery_request",
                entity_id=delivery_request.id,
                description=reason,
            )
        )
        self.db.commit()
        return assignment

    def admin_dispatch_logs(self, delivery_request_id: uuid.UUID) -> list[DispatchLog]:
        """Dispatch audit trail (spec §61-63) — one row per dispatch
        decision (batch sent, accepted, rejected, no-candidate, price
        bump) for this delivery, oldest first."""
        self._get_delivery_request(delivery_request_id)
        return self.dispatch_logs.list_for_delivery(delivery_request_id)

    def admin_retry_dispatch(
        self, admin_user: User, delivery_request_id: uuid.UUID
    ) -> DeliveryRequest:
        """Admin dispatch control (spec §63, §98, §108-109) — force a fresh
        matching round. Valid from SEARCHING/OFFER_SENT (any outstanding
        offers are cancelled first) or FAILED (radius was exhausted and
        nobody retried/cancelled yet — the same reset
        `OrderService.retry_driver_search` gives the buyer's own retry
        button, just admin-triggered)."""
        delivery_request = self._get_delivery_request(delivery_request_id)
        if delivery_request.status not in (
            DeliveryRequestStatus.SEARCHING,
            DeliveryRequestStatus.OFFER_SENT,
            DeliveryRequestStatus.FAILED,
        ):
            raise InvalidDeliveryTransitionError(
                f"Cannot retry dispatch for a delivery already {delivery_request.status}"
            )
        if delivery_request.status == DeliveryRequestStatus.OFFER_SENT:
            self.offers.cancel_all_sent_offers(delivery_request_id)
        if delivery_request.status == DeliveryRequestStatus.FAILED:
            delivery_request.search_attempts = 0
        delivery_request.status = DeliveryRequestStatus.SEARCHING

        self.db.add(
            AdminAction(
                admin_user_id=admin_user.id,
                action="DISPATCH_RETRY_FORCED",
                entity_type="delivery_request",
                entity_id=delivery_request.id,
            )
        )
        self.db.commit()
        self.matching.find_and_offer(delivery_request)
        return delivery_request

    def admin_cancel_dispatch(
        self, admin_user: User, delivery_request_id: uuid.UUID, *, reason: str | None
    ) -> DeliveryRequest:
        """Admin dispatch control (spec §63, §98, §108-109) — force-abandon
        a delivery still in the dispatch pipeline. Cancels any active
        assignment/outstanding offers and frees the driver, then marks the
        delivery FAILED — the same terminal state
        `release_stale_delivery_job` already uses when search simply runs
        out on its own (see that worker's docstring for why the order
        itself is deliberately left alone: the buyer decides next via
        retry_driver_search/cancel_order)."""
        delivery_request = self._get_delivery_request(delivery_request_id)
        if delivery_request.status not in _REASSIGNABLE:
            raise InvalidDeliveryTransitionError(
                f"Cannot cancel dispatch for a delivery already {delivery_request.status}"
            )

        now = datetime.now(UTC)
        current = self.assignments.get_active_by_delivery_request(delivery_request_id)
        freed_driver = None
        if current is not None:
            freed_driver = current.driver
            current.cancelled_at = now
            current.cancellation_reason = DriverCancellationReason.OTHER
            if freed_driver.status in (DriverStatus.BUSY, DriverStatus.ON_DELIVERY):
                freed_driver.status = DriverStatus.AVAILABLE
        self.offers.cancel_all_sent_offers(delivery_request_id)

        delivery_request.status = DeliveryRequestStatus.FAILED

        order = delivery_request.order
        self.notifications.create(
            order.buyer.user_id,
            NotificationType.NO_DRIVER_AVAILABLE,
            "Yetkazib berish bekor qilindi",
            f"{order.order_number} uchun yetkazib berish admin tomonidan bekor qilindi. "
            "Qayta urinib ko'ring yoki buyurtmani bekor qiling.",
            data={"order_id": str(order.id)},
        )
        if freed_driver is not None:
            self.notifications.create(
                freed_driver.user_id,
                NotificationType.JOB_CANCELLED,
                "Topshiriq bekor qilindi",
                f"{order.order_number} — admin tomonidan bekor qilindi",
            )

        self.db.add(
            AdminAction(
                admin_user_id=admin_user.id,
                action="DISPATCH_CANCELLED",
                entity_type="delivery_request",
                entity_id=delivery_request.id,
                description=reason,
            )
        )
        self.db.commit()
        return delivery_request
