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
    DocumentStatus,
    DriverAdminStatus,
    DriverStatus,
    VehicleDocumentType,
    VehicleType,
    VerificationStatus,
)


class DriverProfile(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "driver_profiles"
    __table_args__ = (
        CheckConstraint("rating >= 0 AND rating <= 5", name="rating_range"),
        CheckConstraint(
            "acceptance_rate >= 0 AND acceptance_rate <= 100", name="acceptance_rate_range"
        ),
        Index("ix_driver_profiles_current_location", "current_location", postgresql_using="gist"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    license_number: Mapped[str | None] = mapped_column(String(50))
    verification_status: Mapped[VerificationStatus] = mapped_column(
        Enum(VerificationStatus, name="verification_status"),
        nullable=False,
        default=VerificationStatus.PENDING,
        index=True,
    )
    status: Mapped[DriverStatus] = mapped_column(
        Enum(DriverStatus, name="driver_status"),
        nullable=False,
        default=DriverStatus.OFFLINE,
        index=True,
    )
    rating: Mapped[float] = mapped_column(Numeric(3, 2), nullable=False, default=0)
    total_deliveries: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    acceptance_rate: Mapped[float] = mapped_column(Numeric(5, 2), nullable=False, default=0)
    # Phase 11 spec §14 — admin suspend/unsuspend, independent of the
    # OFFLINE/AVAILABLE/BUSY/ON_DELIVERY operational state machine above
    # (which matching/offers key off directly) — mirrors FarmerStatus/
    # BuyerStatus. See require_approved_driver() in core/dependencies.py.
    admin_status: Mapped[DriverAdminStatus] = mapped_column(
        Enum(DriverAdminStatus, name="driver_admin_status"),
        nullable=False,
        default=DriverAdminStatus.ACTIVE,
        index=True,
    )

    # Mirrors the latest ping for fast nearby-driver search (GIST index above).
    # Full breadcrumb history lives in DriverLocation; the very latest fix is
    # also cached in Redis by the matching service for sub-second reads.
    current_location: Mapped[str | None] = mapped_column(
        Geography(geometry_type="POINT", srid=4326)
    )
    current_location_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped["User"] = relationship(back_populates="driver_profile")
    vehicles: Mapped[list["Vehicle"]] = relationship(
        back_populates="driver", cascade="all, delete-orphan", passive_deletes=True
    )
    locations: Mapped[list["DriverLocation"]] = relationship(
        back_populates="driver", cascade="all, delete-orphan", passive_deletes=True
    )


class Vehicle(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "vehicles"
    __table_args__ = (CheckConstraint("capacity_kg > 0", name="capacity_kg_positive"),)

    driver_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("driver_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    vehicle_type: Mapped[VehicleType] = mapped_column(
        Enum(VehicleType, name="vehicle_type"), nullable=False, index=True
    )
    brand: Mapped[str | None] = mapped_column(String(100))
    model: Mapped[str | None] = mapped_column(String(100))
    plate_number: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    capacity_kg: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    year: Mapped[int | None] = mapped_column(Integer)
    is_active: Mapped[bool] = mapped_column(nullable=False, default=True, index=True)

    driver: Mapped["DriverProfile"] = relationship(back_populates="vehicles")
    documents: Mapped[list["VehicleDocument"]] = relationship(
        back_populates="vehicle", cascade="all, delete-orphan", passive_deletes=True
    )


class VehicleDocument(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "vehicle_documents"

    vehicle_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("vehicles.id", ondelete="CASCADE"), nullable=False
    )
    document_type: Mapped[VehicleDocumentType] = mapped_column(
        Enum(VehicleDocumentType, name="vehicle_document_type"), nullable=False
    )
    document_number: Mapped[str | None] = mapped_column(String(100))
    file_url: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[DocumentStatus] = mapped_column(
        Enum(DocumentStatus, name="document_status"), nullable=False, default=DocumentStatus.PENDING
    )
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    vehicle: Mapped["Vehicle"] = relationship(back_populates="documents")


class DriverLocation(UUIDMixin, Base):
    """Append-only breadcrumb history (analytics/replay). Live matching reads
    DriverProfile.current_location / Redis instead of scanning this table."""

    __tablename__ = "driver_locations"
    __table_args__ = (Index("ix_driver_locations_location", "location", postgresql_using="gist"),)

    driver_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("driver_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    location: Mapped[str] = mapped_column(
        Geography(geometry_type="POINT", srid=4326), nullable=False
    )
    latitude: Mapped[float] = mapped_column(Numeric(9, 6), nullable=False)
    longitude: Mapped[float] = mapped_column(Numeric(9, 6), nullable=False)
    accuracy: Mapped[float | None] = mapped_column(Numeric(6, 2))
    speed: Mapped[float | None] = mapped_column(Numeric(6, 2))
    heading: Mapped[float | None] = mapped_column(Numeric(5, 2))
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )

    driver: Mapped["DriverProfile"] = relationship(back_populates="locations")
