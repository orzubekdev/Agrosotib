import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.models.base import Base
from app.models.enums import SettingValueType


class PlatformSetting(Base):
    """A single admin-editable config value (spec §54-56) — `key` is the
    primary key (e.g. `"commission_rate"`), `value` is always stored as text
    and cast per `type` by the service layer (never a real column-per-type,
    so adding a new setting never needs a migration). Distinct from
    `app.core.config.Settings` (env-file, deploy-time, restart-required) —
    this table is for values an admin changes at runtime without a
    redeploy; a real integration would have `Settings` read an overridden
    value from here at startup, not attempted in this phase (spec §79 keeps
    scope to the admin control panel itself)."""

    __tablename__ = "platform_settings"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    type: Mapped[SettingValueType] = mapped_column(
        Enum(SettingValueType, name="setting_value_type"), nullable=False
    )
    description: Mapped[str | None] = mapped_column(Text)
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("admin_users.id", ondelete="SET NULL")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    updated_by_admin: Mapped["AdminUser | None"] = relationship()


class FeatureFlag(Base):
    """A simple on/off switch (spec §57) — checked by
    `app.core.feature_flags.is_enabled(key)`. No percentage rollout / user
    targeting in this phase (spec §79 excludes a "complex BI platform"-scale
    feature-flag system; this is the admin-toggle architecture seam)."""

    __tablename__ = "feature_flags"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    description: Mapped[str | None] = mapped_column(Text)
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("admin_users.id", ondelete="SET NULL")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    updated_by_admin: Mapped["AdminUser | None"] = relationship()
