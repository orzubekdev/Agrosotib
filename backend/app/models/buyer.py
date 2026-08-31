import uuid

from sqlalchemy import CheckConstraint, Enum, ForeignKey, Numeric, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDMixin
from app.models.enums import BusinessType, BuyerStatus, VerificationStatus


class BuyerProfile(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "buyer_profiles"
    __table_args__ = (CheckConstraint("rating >= 0 AND rating <= 5", name="rating_range"),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    company_name: Mapped[str] = mapped_column(String(255), nullable=False)
    business_type: Mapped[BusinessType] = mapped_column(
        Enum(BusinessType, name="business_type"), nullable=False, index=True
    )
    tax_id: Mapped[str | None] = mapped_column(String(50))
    description: Mapped[str | None] = mapped_column(Text)
    rating: Mapped[float] = mapped_column(Numeric(3, 2), nullable=False, default=0)
    # ACTIVE/SUSPENDED — a suspended buyer can still log in and view their own
    # data, just not order or change favorites (require_active_buyer(), Phase 5 §19).
    status: Mapped[BuyerStatus] = mapped_column(
        Enum(BuyerStatus, name="buyer_status"),
        nullable=False,
        default=BuyerStatus.ACTIVE,
        index=True,
    )
    # Phase 19 spec §13-14 — business verification, same 3-state shape as
    # FarmerProfile.verification_status. Defaults to PENDING on new rows;
    # backfilled to APPROVED for pre-Phase-19 buyers in the migration so no
    # existing buyer is silently locked out of anything that later starts
    # gating on this (nothing gates on it yet — see docs/business-logic.md
    # §22 for the "review only, not enforced" scoping decision).
    verification_status: Mapped[VerificationStatus] = mapped_column(
        Enum(VerificationStatus, name="verification_status"),
        nullable=False,
        default=VerificationStatus.PENDING,
        index=True,
    )

    user: Mapped["User"] = relationship(back_populates="buyer_profile")
    cart: Mapped["Cart | None"] = relationship(
        back_populates="buyer", uselist=False, cascade="all, delete-orphan"
    )
    orders: Mapped[list["Order"]] = relationship(back_populates="buyer")
    order_groups: Mapped[list["OrderGroup"]] = relationship(back_populates="buyer")
    favorites: Mapped[list["Favorite"]] = relationship(
        back_populates="buyer", cascade="all, delete-orphan", passive_deletes=True
    )
