import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.models.base import Base, TimestampMixin, UUIDMixin
from app.models.enums import AdminRoleName, AdminUserStatus


class AdminRole(UUIDMixin, TimestampMixin, Base):
    """One of the six fixed back-office roles (spec §2). A real table (not
    just the `AdminRoleName` enum) so `role_permissions` is editable data,
    not a code change — SUPER_ADMIN/ADMIN/MODERATOR/FINANCE_MANAGER/
    LOGISTICS_MANAGER/SUPPORT_MANAGER rows are created once by the Phase 11
    migration's data seed and never renamed."""

    __tablename__ = "admin_roles"

    name: Mapped[AdminRoleName] = mapped_column(
        Enum(AdminRoleName, name="admin_role_name"), unique=True, nullable=False
    )
    description: Mapped[str | None] = mapped_column(Text)

    role_permissions: Mapped[list["RolePermission"]] = relationship(
        back_populates="admin_role", cascade="all, delete-orphan", passive_deletes=True
    )


class Permission(UUIDMixin, Base):
    """A single grantable capability, e.g. `"farmers.verify"` (spec §3).
    `code` is what `require_permission()` checks against — human-readable,
    dotted `resource.action` convention, never renamed once shipped (any
    role_permissions row referencing it would silently lose meaning)."""

    __tablename__ = "permissions"

    code: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class RolePermission(Base):
    """Many-to-many join, `admin_role_id` + `permission_id` composite PK —
    no surrogate id needed, this table is never referenced by anything
    else."""

    __tablename__ = "role_permissions"

    admin_role_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("admin_roles.id", ondelete="CASCADE"),
        primary_key=True,
    )
    permission_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("permissions.id", ondelete="CASCADE"),
        primary_key=True,
    )

    admin_role: Mapped["AdminRole"] = relationship(back_populates="role_permissions")
    permission: Mapped["Permission"] = relationship()


class AdminUser(UUIDMixin, TimestampMixin, Base):
    """A back-office operator account — deliberately a *separate* identity
    from the marketplace's phone+OTP `users` table (spec §1: "Admin oddiy
    user loginidan alohida permission systemga ega bo'lsin"), authenticating
    via email+password instead. Still linked 1:1 to a `users` row
    (`user_id`, itself `role=ADMIN`) so every existing admin-audited write
    (`AdminAction.admin_user_id`, this phase's own `AuditLog`) keeps
    resolving to a real, FK-able `users.id` regardless of which system
    issued the caller's token — see `core/dependencies.py::
    get_current_admin_principal` for how both token types converge on the
    same `User` object."""

    __tablename__ = "admin_users"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    admin_role_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("admin_roles.id", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[AdminUserStatus] = mapped_column(
        Enum(AdminUserStatus, name="admin_user_status"),
        nullable=False,
        default=AdminUserStatus.ACTIVE,
        index=True,
    )
    # Brute-force protection (spec §66) — mirrors the OTP lockout shape
    # (otp_max_attempts/otp_lockout_seconds) already used for phone auth.
    failed_login_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_login_ip: Mapped[str | None] = mapped_column(String(45))
    two_factor_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # Phase 19 spec §108 — TOTP secret, Fernet-encrypted at rest
    # (app/core/crypto.py) since this is the one credential-adjacent field
    # this table holds; NULL until the admin completes enrollment
    # (`AdminMfaService.enroll`), cleared again on disable.
    two_factor_secret_encrypted: Mapped[str | None] = mapped_column(String(255))

    user: Mapped["User"] = relationship()
    admin_role: Mapped["AdminRole"] = relationship()


class AdminRefreshToken(UUIDMixin, Base):
    """Mirrors `app.models.refresh_token.RefreshToken` exactly (same hash-
    not-raw-JWT storage, same rotation-on-refresh, same device/IP columns —
    spec §66's session/device tracking) but FKs to `admin_users.id` instead
    of `users.id`. Kept as its own table rather than reusing `RefreshToken`
    (whose FK is scoped to `users.id`, one level up from `AdminUser`) so an
    admin session and its linked marketplace-user session are never
    ambiguously comingled in one table."""

    __tablename__ = "admin_refresh_tokens"

    admin_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("admin_users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    jti: Mapped[str] = mapped_column(String(36), unique=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    device_info: Mapped[str | None] = mapped_column(String(255))
    ip_address: Mapped[str | None] = mapped_column(String(45))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    admin_user: Mapped["AdminUser"] = relationship()
