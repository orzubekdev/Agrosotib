"""The one deliberate exception to `SettingsService`'s "view/override layer
only, never read back into live behavior" rule (Phase 11 docstring,
`settings_service.py`) — `MaintenanceModeMiddleware` was, before this phase,
the *only* real flag read; these four (spec §106) are the second. Kept in
their own thin module rather than spread `FeatureFlagRepository(db).
is_enabled(...)` calls across `DriverMatchingService`/`DeliveryFeeService`/
`DriverOfferService` so every dispatch/pricing flag check goes through one
place with one naming convention and one default-value policy (fail open —
a missing/unseeded flag behaves as if the feature is ON, matching each
flag's seeded default in `settings_service.py`)."""

from sqlalchemy.orm import Session

from app.repositories.settings_repository import FeatureFlagRepository

SMART_DISPATCH = "SMART_DISPATCH"
DYNAMIC_PRICING = "DYNAMIC_PRICING"
PARALLEL_OFFERS = "PARALLEL_OFFERS"
SURGE_PRICING = "SURGE_PRICING"

# Mirrors each flag's seeded default in settings_service.py — used only when
# the row hasn't been seeded yet (e.g. a fresh DB before `ensure_seeded()`
# has ever run), so behavior before first admin visit matches behavior after.
_DEFAULTS = {
    SMART_DISPATCH: True,
    DYNAMIC_PRICING: True,
    PARALLEL_OFFERS: False,
    SURGE_PRICING: True,
}


def is_flag_enabled(db: Session, key: str) -> bool:
    return FeatureFlagRepository(db).is_enabled(key, default=_DEFAULTS.get(key, True))
