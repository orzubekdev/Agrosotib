"""Weight-tier -> required vehicle type (spec §11-12). A pure function, not
a class — config-driven via `vehicle_weight_tier_thresholds`/`_types`
(ascending kg cutoffs, one more type than thresholds — the last type is the
catch-all for anything heavier than every threshold)."""

from app.core.config import Settings
from app.models.enums import VehicleType


def determine_required_vehicle_type(weight_kg: float, settings: Settings) -> VehicleType | None:
    thresholds = settings.vehicle_weight_tier_thresholds_list
    types = settings.vehicle_weight_tier_types_list
    if not thresholds or not types or len(types) != len(thresholds) + 1:
        return None  # misconfigured — fail open, matching is unaffected either way
    for threshold, type_name in zip(thresholds, types, strict=False):
        if weight_kg <= threshold:
            return VehicleType(type_name)
    return VehicleType(types[-1])
