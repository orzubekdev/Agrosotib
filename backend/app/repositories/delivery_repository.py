import uuid
from datetime import UTC, datetime

from sqlalchemy import and_, func, select

from app.models.delivery import DeliveryRequest, DriverAssignment, DriverOffer
from app.models.enums import DeliveryRequestStatus, DriverOfferStatus
from app.repositories.base import BaseRepository


class DeliveryRequestRepository(BaseRepository[DeliveryRequest]):
    model = DeliveryRequest

    def get_by_order(self, order_id: uuid.UUID) -> DeliveryRequest | None:
        return self.db.scalars(
            select(DeliveryRequest).where(DeliveryRequest.order_id == order_id)
        ).first()

    def lock(self, delivery_request_id: uuid.UUID) -> DeliveryRequest | None:
        """SELECT ... FOR UPDATE — held for the rest of the caller's
        transaction. Used before any status transition that must not race
        (accepting an offer, spec §23)."""
        stmt = (
            select(DeliveryRequest)
            .where(DeliveryRequest.id == delivery_request_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self.db.scalars(stmt).first()

    def list_searching(self) -> list[DeliveryRequest]:
        """Requests still waiting for a driver — the retry job's input set."""
        return list(
            self.db.scalars(
                select(DeliveryRequest).where(
                    DeliveryRequest.status == DeliveryRequestStatus.SEARCHING
                )
            )
        )

    def count_by_status(self, status: DeliveryRequestStatus) -> int:
        return (
            self.db.scalar(
                select(func.count())
                .select_from(DeliveryRequest)
                .where(DeliveryRequest.status == status)
            )
            or 0
        )

    def count_active(self) -> int:
        """SEARCHING through IN_TRANSIT — anything still "in flight" for the
        admin realtime dashboard (spec §49)."""
        active = (
            DeliveryRequestStatus.SEARCHING,
            DeliveryRequestStatus.OFFER_SENT,
            DeliveryRequestStatus.ASSIGNED,
            DeliveryRequestStatus.DRIVER_ARRIVED,
            DeliveryRequestStatus.PICKED_UP,
            DeliveryRequestStatus.IN_TRANSIT,
        )
        return (
            self.db.scalar(
                select(func.count())
                .select_from(DeliveryRequest)
                .where(DeliveryRequest.status.in_(active))
            )
            or 0
        )

    def list_stale_assigned(self, *, older_than: datetime) -> list[DeliveryRequest]:
        """Deliveries still ASSIGNED/DRIVER_ARRIVED/PICKED_UP/IN_TRANSIT
        whose most recent stage started before the SLA cutoff — the
        `delivery_sla_worker`'s input set (spec §50-51)."""
        stmt = select(DeliveryRequest).where(
            DeliveryRequest.status.in_(
                (
                    DeliveryRequestStatus.ASSIGNED,
                    DeliveryRequestStatus.DRIVER_ARRIVED,
                    DeliveryRequestStatus.PICKED_UP,
                    DeliveryRequestStatus.IN_TRANSIT,
                )
            ),
            DeliveryRequest.updated_at < older_than,
        )
        return list(self.db.scalars(stmt))

    def list_stale_searching(
        self, *, older_than: datetime, min_attempts: int
    ) -> list[DeliveryRequest]:
        """Still-SEARCHING requests that exhausted their retry budget and
        have sat unresolved past the staleness window — the input set for
        `release_stale_delivery_job` (Phase 13 spec §67-68)."""
        stmt = select(DeliveryRequest).where(
            DeliveryRequest.status == DeliveryRequestStatus.SEARCHING,
            DeliveryRequest.search_attempts >= min_attempts,
            DeliveryRequest.created_at < older_than,
        )
        return list(self.db.scalars(stmt))

    def list_paginated(
        self,
        *,
        status: DeliveryRequestStatus | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[DeliveryRequest], int]:
        """Admin delivery monitor (Phase 8 spec §55)."""
        base = select(DeliveryRequest)
        if status is not None:
            base = base.where(DeliveryRequest.status == status)

        total = self.db.scalar(select(func.count()).select_from(base.subquery())) or 0
        items = list(
            self.db.scalars(
                base.order_by(DeliveryRequest.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return items, total


class DriverOfferRepository(BaseRepository[DriverOffer]):
    model = DriverOffer

    def list_by_delivery_request(self, delivery_request_id: uuid.UUID) -> list[DriverOffer]:
        return list(
            self.db.scalars(
                select(DriverOffer).where(DriverOffer.delivery_request_id == delivery_request_id)
            )
        )

    def get_owned(self, offer_id: uuid.UUID, driver_id: uuid.UUID) -> DriverOffer | None:
        return self.db.scalars(
            select(DriverOffer).where(
                DriverOffer.id == offer_id, DriverOffer.driver_id == driver_id
            )
        ).first()

    def list_pending_for_driver(self, driver_id: uuid.UUID) -> list[DriverOffer]:
        return list(
            self.db.scalars(
                select(DriverOffer).where(
                    DriverOffer.driver_id == driver_id, DriverOffer.status == DriverOfferStatus.SENT
                )
            )
        )

    def acceptance_stats(self, driver_id: uuid.UUID) -> tuple[int, int]:
        """(accepted_count, respondable_total) for spec §53's
        `accepted_offers / total_offers * 100`. CANCELLED offers (lost the
        race to another driver, never the fault of this one) are excluded
        from the denominator; EXPIRED counts against the driver same as an
        explicit REJECTED, per spec §53's own note that expired offers may
        count."""
        respondable = (
            DriverOfferStatus.ACCEPTED,
            DriverOfferStatus.REJECTED,
            DriverOfferStatus.EXPIRED,
        )
        total = (
            self.db.scalar(
                select(func.count())
                .select_from(DriverOffer)
                .where(DriverOffer.driver_id == driver_id, DriverOffer.status.in_(respondable))
            )
            or 0
        )
        accepted = (
            self.db.scalar(
                select(func.count())
                .select_from(DriverOffer)
                .where(
                    DriverOffer.driver_id == driver_id,
                    DriverOffer.status == DriverOfferStatus.ACCEPTED,
                )
            )
            or 0
        )
        return accepted, total

    def list_by_driver_paginated(
        self,
        driver_id: uuid.UUID,
        *,
        status: DriverOfferStatus | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[DriverOffer], int]:
        base = select(DriverOffer).where(DriverOffer.driver_id == driver_id)
        if status is not None:
            base = base.where(DriverOffer.status == status)

        total = self.db.scalar(select(func.count()).select_from(base.subquery())) or 0
        items = list(
            self.db.scalars(
                base.order_by(DriverOffer.sent_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return items, total

    def already_offered_driver_ids(self, delivery_request_id: uuid.UUID) -> list[uuid.UUID]:
        """Drivers who already have a non-terminal-failure offer for this
        request — used so a retry round doesn't re-offer someone who already
        rejected/was cancelled in an earlier round (still excluded; only a
        driver who never saw this request is a fresh candidate)."""
        stmt = select(DriverOffer.driver_id).where(
            DriverOffer.delivery_request_id == delivery_request_id
        )
        return list(self.db.scalars(stmt))

    def cancel_other_sent_offers(
        self, delivery_request_id: uuid.UUID, *, except_offer_id: uuid.UUID
    ) -> list[DriverOffer]:
        """Once one driver accepts, every other SENT offer for the same
        request is CANCELLED — spec §22 ("qolgan offers CANCELLED
        qilinadi"). Returns the cancelled rows (not just a count) so the
        caller can push an OFFER_CANCELLED realtime event to each of those
        drivers (Phase 9 spec §42)."""
        stmt = (
            select(DriverOffer)
            .where(
                DriverOffer.delivery_request_id == delivery_request_id,
                DriverOffer.id != except_offer_id,
                DriverOffer.status == DriverOfferStatus.SENT,
            )
            .with_for_update()
        )
        cancelled = list(self.db.scalars(stmt))
        now = datetime.now(UTC)
        for offer in cancelled:
            offer.status = DriverOfferStatus.CANCELLED
            offer.responded_at = now
        self.db.flush()
        return cancelled

    def cancel_all_sent_offers(self, delivery_request_id: uuid.UUID) -> list[DriverOffer]:
        """Admin reassignment (Phase 11 spec §24) — unlike
        `cancel_other_sent_offers`, there's no accepted offer to except;
        every outstanding SENT offer for this request is stale the moment
        an admin force-assigns a specific driver directly."""
        stmt = (
            select(DriverOffer)
            .where(
                DriverOffer.delivery_request_id == delivery_request_id,
                DriverOffer.status == DriverOfferStatus.SENT,
            )
            .with_for_update()
        )
        cancelled = list(self.db.scalars(stmt))
        now = datetime.now(UTC)
        for offer in cancelled:
            offer.status = DriverOfferStatus.CANCELLED
            offer.responded_at = now
        self.db.flush()
        return cancelled

    def expire_stale(self, *, older_than: datetime) -> list[DriverOffer]:
        """Bulk-flip every still-SENT offer older than the timeout to
        EXPIRED and return the rows that were changed (so the caller can act
        on them — e.g. trigger a fresh matching round). Spec §21, the
        offer_expiration_job's core query."""
        stmt = (
            select(DriverOffer)
            .where(DriverOffer.status == DriverOfferStatus.SENT, DriverOffer.sent_at < older_than)
            .with_for_update()
        )
        stale = list(self.db.scalars(stmt))
        now = datetime.now(UTC)
        for offer in stale:
            offer.status = DriverOfferStatus.EXPIRED
            offer.responded_at = now
        self.db.flush()
        return stale


class DriverAssignmentRepository(BaseRepository[DriverAssignment]):
    model = DriverAssignment

    def get_by_idempotency_key(
        self, driver_id: uuid.UUID, idempotency_key: str
    ) -> DriverAssignment | None:
        """Phase 13 spec §82 — a retried accept with the same key from the
        same driver returns the assignment their first attempt already
        created, instead of racing the row-lock check a second time."""
        return self.db.scalars(
            select(DriverAssignment).where(
                DriverAssignment.driver_id == driver_id,
                DriverAssignment.idempotency_key == idempotency_key,
            )
        ).first()

    def get_active_by_delivery_request(
        self, delivery_request_id: uuid.UUID
    ) -> DriverAssignment | None:
        """The one assignment for this request that hasn't been cancelled —
        at most one such row should exist at a time (app-enforced, not a DB
        constraint — see the model docstring)."""
        return self.db.scalars(
            select(DriverAssignment)
            .where(
                DriverAssignment.delivery_request_id == delivery_request_id,
                DriverAssignment.cancelled_at.is_(None),
            )
            .order_by(DriverAssignment.assigned_at.desc())
        ).first()

    def has_ever_been_assigned(self, delivery_request_id: uuid.UUID) -> bool:
        """True the instant a driver first accepts, even if that specific
        assignment is later cancelled/reassigned — the price-freeze guard
        (spec §53, §116) keys off this, not `get_active_by_delivery_request`,
        so a re-offered driver after a cancellation still sees the exact
        price the first driver committed to."""
        stmt = select(DriverAssignment.id).where(
            DriverAssignment.delivery_request_id == delivery_request_id
        )
        return self.db.scalar(stmt) is not None

    def get_active_by_driver(self, driver_id: uuid.UUID) -> DriverAssignment | None:
        """The driver's current job, if any — GET /driver/current-delivery."""
        return self.db.scalars(
            select(DriverAssignment)
            .where(
                DriverAssignment.driver_id == driver_id,
                DriverAssignment.cancelled_at.is_(None),
                DriverAssignment.completed_at.is_(None),
            )
            .order_by(DriverAssignment.assigned_at.desc())
        ).first()

    def list_by_driver_paginated(
        self, driver_id: uuid.UUID, *, page: int = 1, page_size: int = 20
    ) -> tuple[list[DriverAssignment], int]:
        base = select(DriverAssignment).where(DriverAssignment.driver_id == driver_id)
        total = self.db.scalar(select(func.count()).select_from(base.subquery())) or 0
        items = list(
            self.db.scalars(
                base.order_by(DriverAssignment.assigned_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return items, total

    def cancellation_stats(self, driver_id: uuid.UUID) -> tuple[int, int]:
        """(cancelled, total) assignment counts — Phase 11 spec §13/§31's
        "Cancellation Rate", computed at read time (unlike `acceptance_rate`,
        which is a persisted column matching-time queries depend on; this
        one only ever feeds an admin display, so it doesn't need to be)."""
        total = (
            self.db.scalar(
                select(func.count())
                .select_from(DriverAssignment)
                .where(DriverAssignment.driver_id == driver_id)
            )
            or 0
        )
        cancelled = (
            self.db.scalar(
                select(func.count())
                .select_from(DriverAssignment)
                .where(
                    DriverAssignment.driver_id == driver_id,
                    DriverAssignment.cancelled_at.is_not(None),
                )
            )
            or 0
        )
        return cancelled, total

    def count_completed_by_driver(self, driver_id: uuid.UUID) -> int:
        return (
            self.db.scalar(
                select(func.count())
                .select_from(DriverAssignment)
                .where(
                    DriverAssignment.driver_id == driver_id,
                    DriverAssignment.completed_at.is_not(None),
                )
            )
            or 0
        )

    def count_cancelled_by_driver(
        self, driver_id: uuid.UUID, *, since: datetime | None = None
    ) -> int:
        """Spec §76-77 — repeated post-accept cancellation input for both
        the driver quality score and the cancellation-penalty cooldown."""
        stmt = (
            select(func.count())
            .select_from(DriverAssignment)
            .where(
                DriverAssignment.driver_id == driver_id,
                DriverAssignment.cancelled_at.is_not(None),
            )
        )
        if since is not None:
            stmt = stmt.where(DriverAssignment.cancelled_at >= since)
        return self.db.scalar(stmt) or 0

    def count_all_by_driver(self, driver_id: uuid.UUID) -> int:
        """Every assignment this driver has ever accepted (completed,
        cancelled, or in-progress) — the denominator for completion_score
        (spec §19: completed / accepted, not completed / total_deliveries,
        since `DriverProfile.total_deliveries` only counts completions)."""
        return (
            self.db.scalar(
                select(func.count())
                .select_from(DriverAssignment)
                .where(DriverAssignment.driver_id == driver_id)
            )
            or 0
        )

    def on_time_stats(self, driver_id: uuid.UUID, *, tolerance: float = 1.2) -> tuple[int, int]:
        """(on_time, total) pickup-arrival counts — driver quality score's
        on-time component (spec §81-83). "On time" means the actual
        assigned_at -> arrived_at gap stayed within `tolerance`x the ETA
        promised on the DriverOffer the driver accepted
        (estimated_arrival_minutes). Only counts assignments where both
        figures exist; a driver with none yet contributes nothing here
        (DriverQualityService treats that as "no signal", not a penalty)."""
        stmt = (
            select(
                DriverAssignment.assigned_at,
                DriverAssignment.arrived_at,
                DriverOffer.estimated_arrival_minutes,
            )
            .join(
                DriverOffer,
                and_(
                    DriverOffer.delivery_request_id == DriverAssignment.delivery_request_id,
                    DriverOffer.driver_id == DriverAssignment.driver_id,
                    DriverOffer.status == DriverOfferStatus.ACCEPTED,
                ),
            )
            .where(
                DriverAssignment.driver_id == driver_id,
                DriverAssignment.arrived_at.is_not(None),
                DriverOffer.estimated_arrival_minutes.is_not(None),
            )
        )
        rows = self.db.execute(stmt).all()
        total = len(rows)
        on_time = 0
        for assigned_at, arrived_at, eta_minutes in rows:
            actual_minutes = (arrived_at - assigned_at).total_seconds() / 60
            if actual_minutes <= float(eta_minutes) * tolerance:
                on_time += 1
        return on_time, total

    def count_completed_since(self, driver_id: uuid.UUID, since: datetime) -> int:
        return (
            self.db.scalar(
                select(func.count())
                .select_from(DriverAssignment)
                .where(
                    DriverAssignment.driver_id == driver_id,
                    DriverAssignment.completed_at.is_not(None),
                    DriverAssignment.completed_at >= since,
                )
            )
            or 0
        )
