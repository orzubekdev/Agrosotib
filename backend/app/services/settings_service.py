"""Platform settings + feature flags (Phase 11 spec §54-58). `PlatformSetting`/
`FeatureFlag` are the admin-editable *view/override* layer — actual runtime
behavior still reads `app.core.config.Settings` (env-file, deploy-time)
directly, as it always has; wiring `Settings` to read an override from here
at request time is a deliberate non-goal of this phase (spec §79 keeps
scope to the control panel itself, not a live-config-reload system). The
catalog below is seeded with `app.core.config`'s current defaults so the
admin sees today's real numbers on first visit, not a placeholder.
"""

import uuid
from decimal import Decimal, InvalidOperation

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import (
    FeatureFlagNotFoundError,
    InvalidSettingValueError,
    SettingNotFoundError,
)
from app.models.enums import SettingValueType
from app.models.platform_setting import FeatureFlag, PlatformSetting
from app.repositories.settings_repository import FeatureFlagRepository, PlatformSettingRepository

# key -> (type, description, default value as str)
_SETTINGS_CATALOG: dict[str, tuple[SettingValueType, str]] = {
    "commission_rate": (SettingValueType.DECIMAL, "Platform commission rate (0-1)"),
    "delivery_base_price": (SettingValueType.DECIMAL, "Delivery base price, UZS"),
    "delivery_price_per_km": (SettingValueType.DECIMAL, "Delivery price per km, UZS"),
    "driver_payout_percentage": (SettingValueType.DECIMAL, "Driver's share of delivery fee (0-1)"),
    "min_payout_amount": (SettingValueType.DECIMAL, "Minimum payout amount, UZS"),
    "driver_offer_timeout_seconds": (SettingValueType.INTEGER, "Driver offer response window"),
    "driver_search_radii": (SettingValueType.STRING, "Comma-separated expanding search radii, km"),
    "minimum_order_amount": (SettingValueType.DECIMAL, "Minimum order subtotal, UZS (0 = none)"),
    # Dynamic/surge pricing architecture (Phase 13 spec §36-37) — the
    # multiplier itself is never read/applied anywhere yet (deliberately
    # OFF by default, same non-goal as the rest of this catalog not being
    # wired back into live `Settings` reads); this is the admin-visible
    # seam a future surge-pricing pass would read from.
    "SURGE_ENABLED": (SettingValueType.BOOLEAN, "Enable dynamic/surge delivery pricing"),
    "SURGE_MULTIPLIER_MAX": (SettingValueType.DECIMAL, "Maximum surge multiplier (1.0 = no surge)"),
}

_FEATURE_FLAG_CATALOG: dict[str, tuple[str, bool]] = {
    "ENABLE_DRIVER_TRACKING": ("Live driver location tracking", True),
    "ENABLE_ONLINE_PAYMENT": ("Online payment (mock provider)", True),
    "ENABLE_PUSH_NOTIFICATIONS": ("Push notification fan-out", True),
    "ENABLE_CHAT": ("Buyer<->driver in-app chat", False),
    "ENABLE_NEW_CHECKOUT": ("Current checkout flow", True),
    "MAINTENANCE_MODE": ("Platform-wide maintenance mode (spec §58)", False),
    # Phase 16 spec §106 — unlike every flag above (and unlike
    # PlatformSetting's own long-standing SURGE_ENABLED/SURGE_MULTIPLIER_MAX
    # entries, which stay view-only per this module's docstring), these
    # four are read live at the exact call sites named in
    # `app/services/feature_flags.py` — a deliberate, narrow exception to
    # the "view/override layer only" rule, scoped to dispatch/pricing only.
    "SMART_DISPATCH": ("Automatic driver search/offer/assign (off = manual dispatch only)", True),
    "DYNAMIC_PRICING": ("Pricing-rule + surge engine (off = legacy flat formula)", True),
    "PARALLEL_OFFERS": ("Reserved for a future non-batch offer strategy", False),
    "SURGE_PRICING": ("Demand/supply surge multiplier on top of dynamic pricing", True),
}


def _default_settings_values() -> dict[str, str]:
    s = get_settings()
    return {
        "commission_rate": str(s.platform_commission_rate),
        "delivery_base_price": str(s.delivery_base_price),
        "delivery_price_per_km": str(s.delivery_price_per_km),
        "driver_payout_percentage": str(s.driver_payout_percentage),
        "min_payout_amount": str(s.min_payout_amount),
        "driver_offer_timeout_seconds": str(s.driver_offer_timeout_seconds),
        "driver_search_radii": s.driver_search_radii,
        "minimum_order_amount": "0",
        "SURGE_ENABLED": "false",
        "SURGE_MULTIPLIER_MAX": "1.0",
    }


def _validate(type_: SettingValueType, value: str) -> None:
    try:
        if type_ == SettingValueType.INTEGER:
            int(value)
        elif type_ == SettingValueType.DECIMAL:
            Decimal(value)
        elif type_ == SettingValueType.BOOLEAN:
            if value.lower() not in ("true", "false"):
                raise ValueError
        # STRING/JSON: no further validation — free text.
    except (ValueError, InvalidOperation) as exc:
        raise InvalidSettingValueError(f"Invalid value for type {type_.value}: {value}") from exc


class SettingsService:
    def __init__(self, db: Session):
        self.db = db
        self.settings = PlatformSettingRepository(db)
        self.flags = FeatureFlagRepository(db)

    def ensure_seeded(self) -> None:
        """Idempotent — inserts any catalog key missing from the DB. Called
        by `scripts/seed.py` and safe to call from a request path too."""
        defaults = _default_settings_values()
        for key, (type_, description) in _SETTINGS_CATALOG.items():
            if self.settings.get(key) is None:
                self.settings.create(
                    PlatformSetting(
                        key=key, value=defaults[key], type=type_, description=description
                    )
                )
        for key, (name, default_enabled) in _FEATURE_FLAG_CATALOG.items():
            if self.flags.get(key) is None:
                self.flags.create(
                    FeatureFlag(key=key, name=name, is_enabled=default_enabled, description=name)
                )
        self.db.commit()

    def list_settings(self) -> list[PlatformSetting]:
        self.ensure_seeded()
        return self.settings.list_all()

    def get_setting(self, key: str) -> PlatformSetting:
        setting = self.settings.get(key)
        if setting is None:
            raise SettingNotFoundError(f"Unknown setting: {key}")
        return setting

    def update_setting(
        self, key: str, value: str, *, updated_by: uuid.UUID | None
    ) -> PlatformSetting:
        setting = self.get_setting(key)
        _validate(setting.type, value)
        setting.value = value
        setting.updated_by = updated_by
        self.db.commit()
        return setting

    def list_flags(self) -> list[FeatureFlag]:
        self.ensure_seeded()
        return self.flags.list_all()

    def get_flag(self, key: str) -> FeatureFlag:
        flag = self.flags.get(key)
        if flag is None:
            raise FeatureFlagNotFoundError(f"Unknown feature flag: {key}")
        return flag

    def set_flag(self, key: str, is_enabled: bool, *, updated_by: uuid.UUID | None) -> FeatureFlag:
        flag = self.get_flag(key)
        flag.is_enabled = is_enabled
        flag.updated_by = updated_by
        self.db.commit()
        return flag

    def is_maintenance_mode(self) -> bool:
        return self.flags.is_enabled("MAINTENANCE_MODE", default=False)


CRITICAL_SETTING_KEYS = frozenset(
    {"commission_rate", "driver_payout_percentage", "min_payout_amount"}
)
