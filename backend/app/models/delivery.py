import uuid
from datetime import datetime

from geoalchemy2 import Geography
from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDMixin
from app.models.enums import (
    AssignmentType,
    DeliveryRequestStatus,
    DriverCancellationReason,
    DriverOfferStatus,
    RejectionReason,
    VehicleType,
)


class DeliveryRequest(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "delivery_requests"
    __table_args__ = (
        CheckConstraint("cargo_weight_kg > 0", name="cargo_weight_kg_positive"),
        Index("ix_delivery_requests_pickup_location", "pickup_location", postgresql_using="gist"),
        Index(
            "ix_delivery_requests_destination_location",
            "destination_location",
            postgresql_using="gist",
        ),
    )

    order_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("orders.id", ondelete="RESTRICT"),
        unique=True,
        nullable=False,
    )
    pickup_location: Mapped[str] = mapped_column(
        Geography(geometry_type="POINT", srid=4326), nullable=False
    )
    destination_location: Mapped[str] = mapped_column(
        Geography(geometry_type="POINT", srid=4326), nullable=False
    )
    cargo_weight_kg: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    cargo_volume: Mapped[float | None] = mapped_column(Numeric(10, 2))
    vehicle_type_required: Mapped[VehicleType | None] = mapped_column(
        Enum(VehicleType, name="vehicle_type")
    )
    distance_km: Mapped[float | None] = mapped_column(Numeric(8, 2))
    # Pricing breakdown (docs/business-logic.md §5) — filled in once the
    # pricing service computes them, so all nullable at creation time.
    base_price: Mapped[float | None] = mapped_column(Numeric(12, 2))
    distance_price: Mapped[float | None] = mapped_column(Numeric(12, 2))
    weight_price: Mapped[float | None] = mapped_column(Numeric(12, 2))
    vehicle_fee: Mapped[float | None] = mapped_column(Numeric(12, 2))
    urgency_fee: Mapped[float | None] = mapped_column(Numeric(12, 2))
    # Phase 16 spec §49 breakdown — additive on the flat-column shape
    # above rather than a separate `delivery_price_breakdown` table (same
    # "extend, don't duplicate" call as the original five columns).
    time_fee: Mapped[float | None] = mapped_column(Numeric(12, 2))
    demand_fee: Mapped[float | None] = mapped_column(Numeric(12, 2))
    discount: Mapped[float | None] = mapped_column(Numeric(12, 2))
    total_price: Mapped[float | None] = mapped_column(Numeric(12, 2))
    # Spec §50 — bumped every time `DeliveryFeeService.calculate()` (or its
    # no-driver price-bump caller) actually recomputes a price for this
    # request; frozen at whatever value it holds once a `DriverAssignment`
    # exists — see `DeliveryFeeService.assert_not_frozen()`.
    pricing_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="UZS")
    status: Mapped[DeliveryRequestStatus] = mapped_column(
        Enum(DeliveryRequestStatus, name="delivery_request_status"),
        nullable=False,
        default=DeliveryRequestStatus.SEARCHING,
        index=True,
    )
    # Delivery-completion proof (Phase 8 spec §33-34): buyer gets a plaintext
    # code; only its SHA-256 hash is ever persisted. expires_at/attempts
    # bound brute-forcing — DeliveryService enforces both.
    delivery_code_hash: Mapped[str | None] = mapped_column(String(64))
    delivery_code_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    delivery_code_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    search_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    order: Mapped["Order"] = relationship(back_populates="delivery_request")
    offers: Mapped[list["DriverOffer"]] = relationship(
        back_populates="delivery_request", cascade="all, delete-orphan", passive_deletes=True
    )
    assignments: Mapped[list["DriverAssignment"]] = relationship(
        back_populates="delivery_request",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="DriverAssignment.assigned_at",
    )


class DriverOffer(UUIDMixin, Base):
    __tablename__ = "driver_offers"

    delivery_request_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("delivery_requests.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    driver_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("driver_profiles.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    offered_price: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    distance_to_pickup_km: Mapped[float | None] = mapped_column(Numeric(8, 2))
    # Phase 13 spec §33-35 — the driver's own cut, shown on the offer/job
    # card *before* accept, computed the same way (driver_payout_split()) as
    # what actually gets paid at completion, so there's nothing hidden.
    driver_earning: Mapped[float | None] = mapped_column(Numeric(12, 2))
    estimated_arrival_minutes: Mapped[float | None] = mapped_column(Numeric(6, 1))
    status: Mapped[DriverOfferStatus] = mapped_column(
        Enum(DriverOfferStatus, name="driver_offer_status"),
        nullable=False,
        default=DriverOfferStatus.SENT,
        index=True,
    )
    rejection_reason: Mapped[RejectionReason | None] = mapped_column(
        Enum(RejectionReason, name="rejection_reason")
    )
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    # Phase 16 spec §23 — persisted so the admin dispatch dashboard and the
    # offer-expiration worker can query "expiring soon" directly in SQL,
    # instead of loading every SENT offer to recompute
    # `sent_at + driver_offer_timeout_seconds` in Python (Phase 8's
    # original approach, kept working via `OfferService._is_expired()` for
    # any pre-Phase-16 row where this might be null).
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    delivery_request: Mapped["DeliveryRequest"] = relationship(back_populates="offers")
    driver: Mapped["DriverProfile"] = relationship()


class DriverAssignment(UUIDMixin, TimestampMixin, Base):
    """One row per driver who was ever assigned to a delivery request — a
    driver cancellation (spec §51) closes the row (`cancelled_at`) and puts
    the request back to SEARCHING, where a fresh assignment row is created
    for whichever driver accepts next (spec §26 "reassignment"). So this is
    *not* one-row-per-delivery-request; `delivery_request_id` is deliberately
    not unique any more (was in Phase 2, before reassignment existed)."""

    __tablename__ = "driver_assignments"
    __table_args__ = (
        Index("ix_driver_assignments_delivery_request_id", "delivery_request_id"),
        Index(
            "uq_driver_assignments_driver_idempotency",
            "driver_id",
            "idempotency_key",
            unique=True,
            postgresql_where="idempotency_key IS NOT NULL",
        ),
    )

    delivery_request_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("delivery_requests.id", ondelete="CASCADE"), nullable=False
    )
    driver_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("driver_profiles.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    # Phase 13 spec §39-40 — a label for analytics/audit, not something
    # dispatch logic branches on. See AssignmentType's own docstring for why
    # AUTO_DISPATCH is defined but never produced by any code path yet.
    assignment_type: Mapped[AssignmentType] = mapped_column(
        Enum(AssignmentType, name="assignment_type"),
        nullable=False,
        default=AssignmentType.DRIVER_ACCEPT,
    )
    # Idempotency-Key support on accept (spec §82) — a retried accept from
    # the same driver with the same key returns the original assignment
    # instead of erroring on "already assigned to someone else" once this
    # driver's own first attempt already won the race.
    idempotency_key: Mapped[str | None] = mapped_column(String(255))
    assigned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # arrived_at (spec §29) and picked_up_at (§30, "Pickup time saqlansin")
    # weren't in the Phase 2 schema — the lifecycle only had a generic
    # started_at/completed_at pair. Added here rather than overloading
    # started_at, since spec §28 wants all five stages distinguishable.
    arrived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    picked_up_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancellation_reason: Mapped[DriverCancellationReason | None] = mapped_column(
        Enum(DriverCancellationReason, name="driver_cancellation_reason")
    )
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Optional proof-of-delivery (spec §75 — "AI shart emas" applies here
    # too: no signature-matching or photo analysis, just evidence storage).
    proof_photo_url: Mapped[str | None] = mapped_column(Text)
    proof_signature_url: Mapped[str | None] = mapped_column(Text)

    delivery_request: Mapped["DeliveryRequest"] = relationship(back_populates="assignments")
    driver: Mapped["DriverProfile"] = relationship()
