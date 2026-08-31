import uuid
from datetime import UTC, date, datetime

from geoalchemy2.elements import WKTElement
from sqlalchemy import delete, func, or_, select

from app.models.driver import DriverLocation, DriverProfile, Vehicle
from app.models.driver_location_history import DriverLocationHistory
from app.models.enums import DriverAdminStatus, DriverStatus, VehicleType, VerificationStatus
from app.models.user import User
from app.repositories.base import BaseRepository


class DriverProfileRepository(BaseRepository[DriverProfile]):
    model = DriverProfile

    def get_by_user_id(self, user_id: uuid.UUID) -> DriverProfile | None:
        return self.db.scalars(
            select(DriverProfile).where(DriverProfile.user_id == user_id)
        ).first()

    def list_available(self) -> list[DriverProfile]:
        return list(
            self.db.scalars(
                select(DriverProfile).where(DriverProfile.status == DriverStatus.AVAILABLE)
            )
        )

    def count_by_status(self, status: DriverStatus) -> int:
        return (
            self.db.scalar(
                select(func.count())
                .select_from(DriverProfile)
                .where(DriverProfile.status == status)
            )
            or 0
        )

    def find_eligible_nearby(
        self,
        *,
        lat: float,
        lng: float,
        radius_km: float,
        cargo_weight_kg: float,
        vehicle_type_required: VehicleType | None,
        exclude_driver_ids: list[uuid.UUID] | None = None,
    ) -> list[tuple[DriverProfile, Vehicle, float]]:
        """Every eligibility rule from Phase 8 spec §15 in one query:
        user active, driver APPROVED + AVAILABLE, has an active vehicle with
        enough capacity (and matching type, if required), current location
        known and within radius. Returns (driver, vehicle, distance_km)
        triples, nearest first. Expired-document exclusion is applied by the
        caller (VehicleRepository.has_expired_document) since it's cheap to
        check only for the shortlist, not worth a correlated subquery here.
        """
        point = WKTElement(f"POINT({lng} {lat})", srid=4326)
        distance_col = func.ST_Distance(DriverProfile.current_location, point) / 1000.0

        stmt = (
            select(DriverProfile, Vehicle, distance_col.label("distance_km"))
            .join(User, DriverProfile.user_id == User.id)
            .join(Vehicle, Vehicle.driver_id == DriverProfile.id)
            .where(
                User.is_active.is_(True),
                DriverProfile.verification_status == VerificationStatus.APPROVED,
                DriverProfile.status == DriverStatus.AVAILABLE,
                DriverProfile.current_location.is_not(None),
                Vehicle.is_active.is_(True),
                Vehicle.capacity_kg >= cargo_weight_kg,
                func.ST_DWithin(DriverProfile.current_location, point, radius_km * 1000),
            )
            .order_by(distance_col)
        )
        if vehicle_type_required is not None:
            stmt = stmt.where(Vehicle.vehicle_type == vehicle_type_required)
        if exclude_driver_ids:
            stmt = stmt.where(DriverProfile.id.not_in(exclude_driver_ids))

        rows = self.db.execute(stmt).all()
        return [(row[0], row[1], row[2]) for row in rows]

    def list_paginated(
        self,
        *,
        status: DriverStatus | None = None,
        admin_status: DriverAdminStatus | None = None,
        verification_status: VerificationStatus | None = None,
        min_rating: float | None = None,
        vehicle_type: VehicleType | None = None,
        created_after: date | None = None,
        created_before: date | None = None,
        search: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[DriverProfile], int]:
        """Admin driver list (Phase 8 spec §54; `admin_status` added Phase 11
        spec §13 — the SUSPENDED filter option)."""
        base = select(DriverProfile).join(User, DriverProfile.user_id == User.id)
        if vehicle_type is not None:
            base = base.join(Vehicle, Vehicle.driver_id == DriverProfile.id).where(
                Vehicle.vehicle_type == vehicle_type
            )

        if status is not None:
            base = base.where(DriverProfile.status == status)
        if admin_status is not None:
            base = base.where(DriverProfile.admin_status == admin_status)
        if verification_status is not None:
            base = base.where(DriverProfile.verification_status == verification_status)
        if min_rating is not None:
            base = base.where(DriverProfile.rating >= min_rating)
        if created_after is not None:
            base = base.where(DriverProfile.created_at >= created_after)
        if created_before is not None:
            base = base.where(DriverProfile.created_at <= created_before)
        if search:
            pattern = f"%{search}%"
            base = base.where(or_(User.full_name.ilike(pattern), User.phone.ilike(pattern)))

        base = base.distinct()
        total = self.db.scalar(select(func.count()).select_from(base.subquery())) or 0
        items = list(
            self.db.scalars(
                base.order_by(DriverProfile.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return items, total


class DriverLocationRepository(BaseRepository[DriverLocation]):
    model = DriverLocation

    def record(
        self,
        driver_id: uuid.UUID,
        *,
        lat: float,
        lng: float,
        accuracy: float | None = None,
        speed: float | None,
        heading: float | None,
    ) -> DriverLocation:
        location = DriverLocation(
            driver_id=driver_id,
            location=WKTElement(f"POINT({lng} {lat})", srid=4326),
            latitude=lat,
            longitude=lng,
            accuracy=accuracy,
            speed=speed,
            heading=heading,
            recorded_at=datetime.now(UTC),
        )
        self.db.add(location)
        self.db.flush()
        return location

    def get_latest_for_driver(self, driver_id: uuid.UUID) -> DriverLocation | None:
        """Last breadcrumb *before* the ping currently being recorded — the
        GPS anomaly detector's baseline for speed/jump checks (spec §79)."""
        stmt = (
            select(DriverLocation)
            .where(DriverLocation.driver_id == driver_id)
            .order_by(DriverLocation.recorded_at.desc())
            .limit(1)
        )
        return self.db.scalars(stmt).first()

    def delete_older_than(self, cutoff: datetime) -> int:
        """Breadcrumb retention (Phase 8 spec §10, docs/database.md §6) —
        called by the location_cleanup_job."""
        result = self.db.execute(delete(DriverLocation).where(DriverLocation.recorded_at < cutoff))
        self.db.commit()
        return result.rowcount


class DriverLocationHistoryRepository(BaseRepository[DriverLocationHistory]):
    """Per-delivery breadcrumb (Phase 9 spec §15-19) — distinct table from
    `DriverLocationRepository` above; see the model docstring for why."""

    model = DriverLocationHistory

    def record(
        self,
        driver_id: uuid.UUID,
        *,
        delivery_id: uuid.UUID | None,
        lat: float,
        lng: float,
        speed: float | None,
        heading: float | None,
    ) -> DriverLocationHistory:
        entry = DriverLocationHistory(
            driver_id=driver_id,
            delivery_id=delivery_id,
            location=WKTElement(f"POINT({lng} {lat})", srid=4326),
            latitude=lat,
            longitude=lng,
            speed=speed,
            heading=heading,
            recorded_at=datetime.now(UTC),
        )
        self.db.add(entry)
        self.db.flush()
        return entry

    def list_for_delivery(self, delivery_id: uuid.UUID) -> list[DriverLocationHistory]:
        return list(
            self.db.scalars(
                select(DriverLocationHistory)
                .where(DriverLocationHistory.delivery_id == delivery_id)
                .order_by(DriverLocationHistory.recorded_at)
            )
        )

    def delete_older_than(self, cutoff: datetime) -> int:
        result = self.db.execute(
            delete(DriverLocationHistory).where(DriverLocationHistory.recorded_at < cutoff)
        )
        self.db.commit()
        return result.rowcount
