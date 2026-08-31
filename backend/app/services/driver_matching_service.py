"""Driver matching engine (Phase 8 spec §14-22, §49). MVP ranking only —
vehicle capacity, distance, availability, rating (spec §18); no ML.

Flow: DeliveryRequest (SEARCHING) -> expanding-radius eligible-driver search
-> rank -> offer to the top `DRIVER_OFFERS_BATCH_SIZE` candidates, each with
a `DRIVER_OFFER_TIMEOUT_SECONDS` window. Nobody is forced onto a driver — an
offer is exactly that, an offer (spec §72, Yandex-style dispatch).
"""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.delivery import DeliveryRequest, DriverOffer
from app.models.driver import DriverProfile, Vehicle
from app.models.enums import (
    AnalyticsActorType,
    AnalyticsEntityType,
    AnalyticsEventType,
    DeliveryRequestStatus,
    DriverOfferStatus,
    NotificationType,
)
from app.repositories.delivery_repository import (
    DeliveryRequestRepository,
    DriverAssignmentRepository,
    DriverOfferRepository,
)
from app.repositories.dispatch_log_repository import DispatchLogRepository
from app.repositories.driver_cooldown_repository import DriverCooldownRepository
from app.repositories.driver_repository import DriverProfileRepository
from app.repositories.vehicle_repository import VehicleRepository
from app.services.analytics_event_service import AnalyticsEventService
from app.services.commission_service import driver_payout_split
from app.services.delivery_fee_service import DeliveryFeeService
from app.services.event_service import EventService
from app.services.feature_flags import DYNAMIC_PRICING, SMART_DISPATCH, is_flag_enabled
from app.services.notification_service import NotificationService
from app.services.routing_service import SimpleRoutingProvider


def _score(
    *,
    distance_km: float,
    radius_km: float,
    driver: DriverProfile,
    vehicle: Vehicle,
    cargo_weight_kg: float,
    vehicle_type_required,
    now: datetime,
    recent_offer_count: int = 0,
    completion_rate: float | None = None,
) -> float:
    """Lower is better (spec §17). completion_rate (spec §13-14, §19) is
    `completed / total-ever-accepted` for this driver — `None` (a driver
    with zero assignments yet) scores as if perfect, so a brand-new driver
    isn't penalized before they've ever had the chance to complete a job."""
    settings = get_settings()

    distance_score = min(distance_km / radius_km, 1.0) if radius_km > 0 else 0.0
    rating_score = (5 - float(driver.rating)) / 5
    acceptance_score = (100 - float(driver.acceptance_rate)) / 100
    completion_score = (1.0 - completion_rate) if completion_rate is not None else 0.0

    if vehicle_type_required is not None:
        vehicle_match_score = 0.0
    else:
        capacity = float(vehicle.capacity_kg)
        vehicle_match_score = (
            min(max((capacity - cargo_weight_kg) / capacity, 0.0), 1.0) if capacity else 0.0
        )

    if driver.current_location_updated_at is not None:
        idle_minutes = (now - driver.current_location_updated_at).total_seconds() / 60
        idle_time_score = min(idle_minutes / 60, 1.0)
    else:
        idle_time_score = 1.0

    # Fairness (Phase 13 spec §27) — a driver who's had many offers in the
    # last hour scores worse, so the same few drivers don't get every job.
    # Weight defaults to 0.0, so this term is a no-op unless configured.
    fairness_score = min(recent_offer_count / 10, 1.0)

    return (
        distance_score * settings.driver_ranking_weight_distance
        + rating_score * settings.driver_ranking_weight_rating
        + acceptance_score * settings.driver_ranking_weight_acceptance
        + completion_score * settings.driver_ranking_weight_completion
        + vehicle_match_score * settings.driver_ranking_weight_vehicle_match
        + idle_time_score * settings.driver_ranking_weight_idle_time
        + fairness_score * settings.driver_ranking_weight_fairness
    )


class DriverMatchingService:
    def __init__(self, db: Session):
        self.db = db
        self.settings = get_settings()
        self.delivery_requests = DeliveryRequestRepository(db)
        self.offers = DriverOfferRepository(db)
        self.drivers = DriverProfileRepository(db)
        self.vehicles = VehicleRepository(db)
        self.cooldowns = DriverCooldownRepository(db)
        self.assignments = DriverAssignmentRepository(db)
        self.dispatch_logs = DispatchLogRepository(db)
        self.notifications = NotificationService(db)
        self.events = EventService(db)
        self.routing = SimpleRoutingProvider()
        self.analytics = AnalyticsEventService(db)
        self.pricing = DeliveryFeeService(db)

    def _log(
        self,
        delivery_request_id,
        *,
        action: str,
        driver_id=None,
        score=None,
        price=None,
        reason=None,
    ):
        from app.models.dispatch_log import DispatchLog

        self.db.add(
            DispatchLog(
                delivery_request_id=delivery_request_id,
                driver_id=driver_id,
                action=action,
                score=score,
                price=price,
                reason=reason,
            )
        )

    def find_and_offer(self, delivery_request: DeliveryRequest) -> list[DriverOffer]:
        if not is_flag_enabled(self.db, SMART_DISPATCH):
            # Emergency mode (spec §107-109) — leave the request exactly
            # where it is (SEARCHING) for an admin to assign manually via
            # POST /admin/dispatch/{id}/assign. No offers, no radius/
            # attempt bookkeeping change, so nothing here interferes with
            # smart dispatch resuming later if the flag flips back on.
            self._log(delivery_request.id, action="SMART_DISPATCH_DISABLED")
            self.db.commit()
            return []

        order = delivery_request.order
        pickup = order.pickup_address
        if pickup is None:
            return []

        now = datetime.now(UTC)
        exclude_ids = set(self.offers.already_offered_driver_ids(delivery_request.id))
        exclude_ids |= set(self.cooldowns.list_active_driver_ids(now=now))

        candidates: list[tuple[DriverProfile, Vehicle, float, float]] = []
        for radius_km in self.settings.driver_search_radii_km:
            rows = self.drivers.find_eligible_nearby(
                lat=float(pickup.latitude),
                lng=float(pickup.longitude),
                radius_km=radius_km,
                cargo_weight_kg=float(delivery_request.cargo_weight_kg),
                vehicle_type_required=delivery_request.vehicle_type_required,
                exclude_driver_ids=list(exclude_ids),
            )
            rows = [
                (driver, vehicle, distance)
                for driver, vehicle, distance in rows
                if not self.vehicles.has_expired_document(vehicle.id)
            ]
            if rows:
                candidates = [
                    (driver, vehicle, distance, radius_km) for driver, vehicle, distance in rows
                ]
                break

        delivery_request.search_attempts += 1

        if not candidates:
            self._log(
                delivery_request.id,
                action="NO_CANDIDATE_FOUND",
                reason=f"search_attempts={delivery_request.search_attempts}",
            )
            # No-driver escalation's price-adjustment step (spec §34,
            # §114) — radius is already exhausted above; one clean attempt
            # at the original price first (search_attempts == 1), then
            # bump before every retry after that. Never frozen here since
            # a delivery stuck in SEARCHING has, by definition, never had
            # an assignment (assert_not_frozen inside apply_no_driver_bump
            # would otherwise guard this).
            if delivery_request.search_attempts >= 2 and is_flag_enabled(self.db, DYNAMIC_PRICING):
                new_total = self.pricing.apply_no_driver_bump(delivery_request)
                self._log(
                    delivery_request.id,
                    action="PRICE_RECALCULATED",
                    price=new_total,
                    reason="NO_DRIVER_PRICE_BUMP",
                )
            self.db.commit()
            return []

        fairness_window_start = now - timedelta(
            seconds=self.settings.driver_reject_cooldown_seconds
        )

        def _completion_rate(driver_id) -> float | None:
            total = self.assignments.count_all_by_driver(driver_id)
            if total == 0:
                return None
            completed = self.assignments.count_completed_by_driver(driver_id)
            return completed / total

        scored = [
            (
                row,
                _score(
                    distance_km=row[2],
                    radius_km=row[3],
                    driver=row[0],
                    vehicle=row[1],
                    cargo_weight_kg=float(delivery_request.cargo_weight_kg),
                    vehicle_type_required=delivery_request.vehicle_type_required,
                    now=now,
                    recent_offer_count=(
                        self.cooldowns.count_recent_offers(row[0].id, since=fairness_window_start)
                        if self.settings.driver_ranking_weight_fairness > 0
                        else 0
                    ),
                    completion_rate=_completion_rate(row[0].id),
                ),
            )
            for row in candidates
        ]
        scored.sort(key=lambda pair: pair[1])
        batch = [row for row, _score_value in scored[: self.settings.driver_offers_batch_size]]
        score_by_driver_id = {row[0].id: score_value for row, score_value in scored}

        offered_price = float(delivery_request.total_price or 0)
        driver_earning, _platform_margin = driver_payout_split(
            Decimal(str(delivery_request.total_price or 0))
        )
        expires_at = now + timedelta(seconds=self.settings.driver_offer_timeout_seconds)
        created: list[DriverOffer] = []
        for driver, _vehicle, distance, _radius in batch:
            eta_minutes = self.routing.calculate_eta(distance)
            offer = DriverOffer(
                delivery_request_id=delivery_request.id,
                driver_id=driver.id,
                offered_price=offered_price,
                distance_to_pickup_km=round(distance, 2),
                driver_earning=float(driver_earning),
                estimated_arrival_minutes=eta_minutes,
                status=DriverOfferStatus.SENT,
                sent_at=now,
                expires_at=expires_at,
            )
            self.db.add(offer)
            created.append(offer)
            self._log(
                delivery_request.id,
                action="OFFER_SENT",
                driver_id=driver.id,
                score=round(score_by_driver_id[driver.id], 4),
                price=offered_price,
            )

        # Spec §3/§60/§63 — the request is now waiting on driver responses,
        # distinct from "still searching, no offers out" (see enums.py's
        # DeliveryRequestStatus docstring).
        delivery_request.status = DeliveryRequestStatus.OFFER_SENT

        self.db.flush()
        for offer in created:
            self.analytics.track(
                AnalyticsEventType.DRIVER_OFFER_SENT,
                actor_type=AnalyticsActorType.SYSTEM,
                entity_type=AnalyticsEntityType.DRIVER_OFFER,
                user_id=offer.driver_id,
                entity_id=offer.id,
            )
        self.db.commit()
        for offer, (driver, *_rest) in zip(created, batch, strict=True):
            self._notify(driver, order, offer, distance_km=offer.distance_to_pickup_km)

        return created

    def simulate(
        self,
        *,
        pickup_lat: float,
        pickup_lng: float,
        cargo_weight_kg: float,
        vehicle_type_required=None,
    ) -> list[dict]:
        """Dispatch simulator (spec §99-102) — the same expanding-radius
        search and `_score()` ranking `find_and_offer()` uses, but read-only:
        no offers created, no delivery request required, no side effects at
        all. Lets an admin preview "who would this go to right now" for a
        hypothetical pickup point before it's a real order."""
        now = datetime.now(UTC)
        candidates: list[tuple[DriverProfile, Vehicle, float, float]] = []
        for radius_km in self.settings.driver_search_radii_km:
            rows = self.drivers.find_eligible_nearby(
                lat=pickup_lat,
                lng=pickup_lng,
                radius_km=radius_km,
                cargo_weight_kg=cargo_weight_kg,
                vehicle_type_required=vehicle_type_required,
                exclude_driver_ids=[],
            )
            rows = [
                (driver, vehicle, distance)
                for driver, vehicle, distance in rows
                if not self.vehicles.has_expired_document(vehicle.id)
            ]
            if rows:
                candidates = [
                    (driver, vehicle, distance, radius_km) for driver, vehicle, distance in rows
                ]
                break

        def _completion_rate(driver_id) -> float | None:
            total = self.assignments.count_all_by_driver(driver_id)
            if total == 0:
                return None
            return self.assignments.count_completed_by_driver(driver_id) / total

        scored = [
            (
                driver,
                distance,
                _score(
                    distance_km=distance,
                    radius_km=radius_km,
                    driver=driver,
                    vehicle=vehicle,
                    cargo_weight_kg=cargo_weight_kg,
                    vehicle_type_required=vehicle_type_required,
                    now=now,
                    completion_rate=_completion_rate(driver.id),
                ),
            )
            for driver, vehicle, distance, radius_km in candidates
        ]
        scored.sort(key=lambda row: row[2])
        return [
            {
                "driver_id": str(driver.id),
                "full_name": driver.user.full_name,
                "rating": float(driver.rating),
                "distance_km": round(distance, 2),
                "score": round(score, 4),
            }
            for driver, distance, score in scored
        ]

    def _notify(
        self, driver: DriverProfile, order, offer: DriverOffer, *, distance_km: float | None
    ) -> None:
        distance_text = f"{distance_km:.1f} km" if distance_km is not None else "yaqin"
        payload = {
            "delivery_request_id": str(offer.delivery_request_id),
            "offer_id": str(offer.id),
            "order_number": order.order_number,
            "price": float(offer.offered_price),
            "distance_km": distance_km,
        }
        self.notifications.create(
            driver.user_id,
            NotificationType.NEW_DRIVER_JOB,
            "Yangi yetkazib berish",
            f"{distance_text} masofada yangi buyurtma mavjud",
            data=payload,
        )
        # Realtime push (spec §42-44) + durable outbox row for the driver's
        # non-in-app notification channels (push/sms/email, per preference).
        self.events.emit_driver_event(
            event_type="NEW_DRIVER_OFFER", driver_id=driver.id, payload=payload
        )
        self.db.commit()
