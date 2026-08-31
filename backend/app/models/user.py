from sqlalchemy import Boolean, Enum, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDMixin
from app.models.enums import Language, UserAccountStatus, UserRole


class User(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "users"

    phone: Mapped[str] = mapped_column(String(20), unique=True, nullable=False, index=True)
    full_name: Mapped[str | None] = mapped_column(String(255))
    # Nullable: a brand-new user exists (and can hold an access token) for the
    # short window between OTP verification and POST /auth/select-role —
    # see docs/business-logic.md and app/services/auth_service.py.
    role: Mapped[UserRole | None] = mapped_column(
        Enum(UserRole, name="user_role"), nullable=True, index=True
    )
    # `is_active` remains the sole login gate (get_current_active_user) —
    # unchanged since Phase 3. `status`/`status_reason` (Phase 11 spec §9)
    # add the richer admin-facing picture on top: ACTIVE keeps is_active
    # True; BLOCKED/SUSPENDED both set is_active False (same login-denial
    # effect) but record *why*, distinctly, for the admin panel.
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    status: Mapped[UserAccountStatus] = mapped_column(
        Enum(UserAccountStatus, name="user_account_status"),
        nullable=False,
        default=UserAccountStatus.ACTIVE,
        index=True,
    )
    status_reason: Mapped[str | None] = mapped_column(Text)
    # Optional — this is still a phone+OTP-first system (Phase 3); email is
    # only ever used for notification delivery + verification (Phase 14
    # spec §73), never as a login credential. Unique only among rows that
    # actually set one (partial index, migration).
    email: Mapped[str | None] = mapped_column(String(255))
    is_email_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    preferred_language: Mapped[Language] = mapped_column(
        Enum(Language, name="language"), nullable=False, default=Language.UZ
    )

    farmer_profile: Mapped["FarmerProfile | None"] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    buyer_profile: Mapped["BuyerProfile | None"] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    driver_profile: Mapped["DriverProfile | None"] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    addresses: Mapped[list["Address"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )
    notifications: Mapped[list["Notification"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )
    refresh_tokens: Mapped[list["RefreshToken"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )
