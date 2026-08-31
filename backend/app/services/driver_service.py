"""Driver's own profile/status/dashboard, and admin driver management
(Phase 8 spec §2-4, §39, §54)."""

import uuid
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.core.exceptions import (
    DriverHasActiveDeliveryError,
    DriverNotApprovedError,
    DriverNotFoundError,
    InvalidDriverStatusTransitionError,
    NoActiveVehicleError,
)
from app.models.admin_action import AdminAction
from app.models.driver import DriverProfile
from app.models.enums import (
    AnalyticsActorType,
    AnalyticsEntityType,
    AnalyticsEventType,
    DriverStatus,
    VerificationStatus,
)
from app.models.user import User
from app.repositories.delivery_repository import DriverAssignmentRepository, DriverOfferRepository
from app.repositories.driver_repository import DriverProfileRepository
from app.repositories.vehicle_repository import VehicleRepository
from app.schemas.driver import (
    DriverAdminStatusUpdate,
    DriverDashboardRead,
    DriverListFilters,
    DriverProfileUpdate,
    DriverStatusUpdate,
    DriverSuspensionUpdate,
    DriverVerificationUpdate,
)
from app.services.analytics_event_service import AnalyticsEventService
from app.services.driver_earnings_service import DriverEarningsService
from app.services.driver_session_service import DriverSessionService

_ONLINE_TOGGLE = {DriverStatus.OFFLINE, DriverStatus.AVAILABLE}


class DriverService:
    def __init__(self, db: Session):
        self.db = db
        self.drivers = DriverProfileRepository(db)
        self.vehicles = VehicleRepository(db)
        self.assignments = DriverAssignmentRepository(db)
        self.offers = DriverOfferRepository(db)
        self.earnings_service = DriverEarningsService(db)
        self.analytics = AnalyticsEventService(db)
        self.sessions = DriverSessionService(db)

    def update_profile(self, driver: DriverProfile, payload: DriverProfileUpdate) -> DriverProfile:
        if payload.license_number is not None:
            driver.license_number = payload.license_number
        self.db.commit()
        return driver

    def set_status(self, driver: DriverProfile, payload: DriverStatusUpdate) -> DriverProfile:
        """OFFLINE <-> AVAILABLE only (spec §4) — BUSY/ON_DELIVERY are set by
        the delivery lifecycle itself (offer accept / delivery complete),
        already rejected at the schema level for direct input here."""
        if payload.status not in _ONLINE_TOGGLE:
            raise InvalidDriverStatusTransitionError(
                f"Cannot set status to {payload.status} directly"
            )

        if payload.status == DriverStatus.AVAILABLE:
            if driver.verification_status != VerificationStatus.APPROVED:
                raise DriverNotApprovedError("Driver account has not been approved yet")
            # Phase 13 spec §86 — "vehicle active" is checked at go-online
            # time now too, not just at offer-accept time (Phase 8), so a
            # driver without a usable vehicle finds out immediately instead
            # of only when an offer they can't actually take arrives.
            vehicles = self.vehicles.list_by_driver(driver.id)
            has_usable_vehicle = any(
                v.is_active and not self.vehicles.has_expired_document(v.id) for v in vehicles
            )
            if not has_usable_vehicle:
                raise NoActiveVehicleError("You have no active, document-valid vehicle")

        if payload.status == DriverStatus.OFFLINE:
            if driver.status in (DriverStatus.BUSY, DriverStatus.ON_DELIVERY):
                raise DriverHasActiveDeliveryError(
                    "Cannot go OFFLINE while you have an active delivery"
                )

        driver.status = payload.status
        if payload.status == DriverStatus.AVAILABLE:
            self.sessions.open(driver.id)
            self.analytics.track(
                AnalyticsEventType.DRIVER_ONLINE,
                actor_type=AnalyticsActorType.DRIVER,
                entity_type=AnalyticsEntityType.DRIVER,
                user_id=driver.user_id,
                entity_id=driver.id,
            )
        else:
            self.sessions.close(driver.id)
            self.analytics.track(
                AnalyticsEventType.DRIVER_OFFLINE,
                actor_type=AnalyticsActorType.DRIVER,
                entity_type=AnalyticsEntityType.DRIVER,
                user_id=driver.user_id,
                entity_id=driver.id,
            )
        self.db.commit()
        return driver

    # -- dashboard / earnings -----------------------------------------------

    def get_dashboard(self, driver: DriverProfile) -> DriverDashboardRead:
        today_start = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
        current = self.assignments.get_active_by_driver(driver.id)

        return DriverDashboardRead(
            status=driver.status,
            rating=float(driver.rating),
            total_deliveries=driver.total_deliveries,
            today_deliveries=self.assignments.count_completed_since(driver.id, today_start),
            today_earnings=self.earnings_service.today_earnings(driver),
            pending_offers=len(self.offers.list_pending_for_driver(driver.id)),
            current_delivery_id=current.delivery_request_id if current else None,
        )

    # -- admin --------------------------------------------------------------

    def admin_list(
        self, filters: DriverListFilters, *, page: int, page_size: int
    ) -> tuple[list[DriverProfile], dict[uuid.UUID, int], int]:
        items, total = self.drivers.list_paginated(
            status=filters.status,
            admin_status=filters.admin_status,
            verification_status=filters.verification_status,
            min_rating=filters.min_rating,
            vehicle_type=filters.vehicle_type,
            created_after=filters.created_after,
            created_before=filters.created_before,
            search=filters.search,
            page=page,
            page_size=page_size,
        )
        vehicle_counts = {d.id: self.vehicles.count_active_by_driver(d.id) for d in items}
        return items, vehicle_counts, total

    def admin_get(self, driver_id: uuid.UUID) -> DriverProfile:
        driver = self.drivers.get(driver_id)
        if driver is None:
            raise DriverNotFoundError("Driver not found")
        return driver

    def vehicles_count(self, driver_id: uuid.UUID) -> int:
        return self.vehicles.count_active_by_driver(driver_id)

    def admin_set_verification(
        self, admin_user: User, driver_id: uuid.UUID, payload: DriverVerificationUpdate
    ) -> DriverProfile:
        driver = self.admin_get(driver_id)
        driver.verification_status = payload.status
        self.db.add(
            AdminAction(
                admin_user_id=admin_user.id,
                action=f"DRIVER_VERIFICATION_{payload.status.value}",
                entity_type="driver_profile",
                entity_id=driver.id,
                description=payload.note,
            )
        )
        if payload.status == VerificationStatus.APPROVED:
            self.analytics.track(
                AnalyticsEventType.USER_VERIFIED,
                actor_type=AnalyticsActorType.ADMIN,
                entity_type=AnalyticsEntityType.DRIVER,
                user_id=driver.user_id,
                entity_id=driver.id,
            )
        self.db.commit()
        return driver

    def admin_set_status(
        self, admin_user: User, driver_id: uuid.UUID, payload: DriverAdminStatusUpdate
    ) -> DriverProfile:
        driver = self.admin_get(driver_id)
        driver.status = payload.status
        self.db.add(
            AdminAction(
                admin_user_id=admin_user.id,
                action=f"DRIVER_STATUS_{payload.status.value}",
                entity_type="driver_profile",
                entity_id=driver.id,
                description=payload.note,
            )
        )
        self.db.commit()
        return driver

    def admin_set_suspension(
        self, admin_user: User, driver_id: uuid.UUID, payload: DriverSuspensionUpdate
    ) -> DriverProfile:
        """Phase 11 spec §14 — suspend/unsuspend, independent of the
        operational `admin_set_status` above (see DriverProfile.admin_status
        docstring)."""
        driver = self.admin_get(driver_id)
        driver.admin_status = payload.status
        self.db.add(
            AdminAction(
                admin_user_id=admin_user.id,
                action=f"DRIVER_SUSPENSION_{payload.status.value}",
                entity_type="driver_profile",
                entity_id=driver.id,
                description=payload.note,
            )
        )
        self.db.commit()
        return driver

    def admin_earnings(self, driver_id: uuid.UUID):
        driver = self.admin_get(driver_id)
        return self.earnings_service.earnings(driver)
