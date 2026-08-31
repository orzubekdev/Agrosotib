from pydantic import BaseModel


class AdminRealtimeSummaryRead(BaseModel):
    """Admin realtime dashboard cards (Phase 9 spec §48-49). Polling-based —
    the same tradeoff Phase 8 made for buyer tracking (docs/business-logic.md
    §12): no map/route integration to build a push-based admin firehose
    around yet, and a 5-10s poll is imperceptible for a monitoring screen."""

    active_orders: int
    active_deliveries: int
    drivers_online: int
    drivers_busy: int
    searching_deliveries: int
    failed_events: int
