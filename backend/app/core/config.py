from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    environment: str = "development"

    database_url: str = "postgresql+psycopg://agrosotib:agrosotib@localhost:5432/agrosotib"
    test_database_url: str = (
        "postgresql+psycopg://agrosotib:agrosotib@localhost:5432/agrosotib_test"
    )
    redis_url: str = "redis://localhost:6379/0"

    jwt_secret_key: str = "change-me"
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 15
    jwt_refresh_token_expire_days: int = 30

    otp_expire_seconds: int = 300
    otp_max_attempts: int = 5
    otp_lockout_seconds: int = 900
    otp_requests_per_minute: int = 3
    otp_requests_per_hour: int = 10
    otp_provider: str = "console"

    allowed_hosts: str = "*"
    max_request_body_bytes: int = 5_000_000

    s3_endpoint_url: str = ""
    s3_access_key: str = ""
    s3_secret_key: str = ""
    s3_bucket_name: str = "agrosotib"

    # Product image storage. STORAGE_BACKEND=local (dev default) saves to disk
    # under MEDIA_ROOT, served via the /media static mount in app.main — swap
    # to "s3" once S3_* above is wired up; ProductImageService doesn't change.
    storage_backend: str = "local"
    media_root: str = "media"
    public_base_url: str = "http://localhost:8000"
    max_image_size_bytes: int = 5_000_000

    fcm_server_key: str = ""
    sms_provider_api_key: str = ""

    # Platform commission — docs/business-logic.md §6. Config-driven, never
    # hardcoded in a service (Phase 7 spec §30).
    platform_commission_rate: float = 0.05

    # Delivery fee formula coefficients (MVP, docs/business-logic.md §5) —
    # base_price + distance_km*price_per_km + weight_kg*price_per_kg +
    # vehicle_fee + urgency_fee. All admin/config-driven, not hardcoded.
    delivery_base_price: float = 30_000
    delivery_price_per_km: float = 2_500
    delivery_price_per_kg: float = 100
    delivery_vehicle_fee: float = 100_000
    delivery_urgency_fee: float = 30_000

    cors_origins: str = "http://localhost:3000,http://localhost:3001"

    # Driver matching / dispatch (Phase 8 spec §16-22).
    driver_search_radii: str = "5,10,20,30"  # km, expanding search rings
    driver_offer_timeout_seconds: int = 30
    driver_offers_batch_size: int = 5
    default_average_speed_kmh: float = 30

    # Delivery pricing (Phase 8 spec §35-36) — the driver-facing formula.
    # Deliberately named distinctly from the Phase 7 platform delivery_* fee
    # settings above: DeliveryFeeService (Phase 7, order-facing "what the
    # buyer pays for delivery") already covers this exact formula shape, so
    # DeliveryPricingService (Phase 8) is a thin alias over it rather than a
    # second, divergent formula — see services/delivery_pricing_service.py.

    # Background-job retry backoff for a delivery stuck in SEARCHING
    # (Phase 8 spec §50), seconds between attempts.
    driver_search_retry_seconds: str = "30,60,120"
    driver_search_max_attempts: int = 5

    # Delivery-code proof of delivery (Phase 8 spec §33-34).
    delivery_code_length: int = 6
    delivery_code_expire_minutes: int = 60
    delivery_code_max_attempts: int = 5

    # Driver ranking weights (Phase 8 spec §17, rebalanced Phase 16 spec
    # §14 to make room for driver_ranking_weight_completion below — the six
    # weights sum to 1.0 again at these defaults, matching spec §14's
    # literal distance=35/vehicle=20/rating=15/acceptance=10/completion=10/
    # availability=10 split). Must not be assumed to sum to 1 in general;
    # DriverMatchingService uses them as-is.
    driver_ranking_weight_distance: float = 0.35
    driver_ranking_weight_rating: float = 0.15
    driver_ranking_weight_acceptance: float = 0.10
    driver_ranking_weight_vehicle_match: float = 0.20
    driver_ranking_weight_idle_time: float = 0.10

    # Outbox pattern (Phase 9 spec §6-9) — backoff between publish retries,
    # and the attempt count at which an event gives up and becomes FAILED
    # (visible at GET /admin/events/failed) rather than retrying forever.
    outbox_retry_seconds: str = "30,60,120,300"
    outbox_max_attempts: int = 4
    outbox_batch_size: int = 50

    # Driver location breadcrumb retention (Phase 9 spec §19).
    location_history_retention_days: int = 30

    # Buyer live-tracking broadcast throttle (Phase 9 spec §20) — a driver
    # may ping every 3s (LocationService's own floor), but the buyer-facing
    # WebSocket push is throttled to at most one broadcast per this window.
    location_broadcast_throttle_seconds: int = 3

    # A location fix older than this is "stale" for buyer UI purposes
    # (Phase 9 spec §21).
    location_stale_seconds: int = 45

    # SLA monitoring (Phase 9 spec §50-51) — how long a delivery may sit in
    # each stage before the SLA worker raises a DELIVERY_DELAY_WARNING.
    sla_driver_assignment_timeout_minutes: int = 10
    sla_pickup_timeout_minutes: int = 20
    sla_delivery_timeout_minutes: int = 90

    # Rate limiting (Phase 9 spec §53) — reuses the same RateLimitService the
    # OTP/location endpoints already use.
    notification_mark_all_rate_limit_per_minute: int = 5
    websocket_connect_rate_limit_per_minute: int = 20

    # Payment, wallet & financial ledger (Phase 10 spec §71).
    default_currency: str = "UZS"
    payment_timeout_seconds: int = 900
    refund_max_days: int = 7
    # Driver keeps this share of delivery_requests.total_price; the rest is
    # the platform's delivery margin (spec §29) — same idea as
    # PLATFORM_COMMISSION_RATE but for the delivery leg instead of the
    # product leg.
    driver_payout_percentage: float = 0.85
    min_payout_amount: float = 50_000
    # Phase 18 spec §68 — no cap by default (0 = unlimited), admin can set
    # a real ceiling without a migration.
    max_payout_amount: float = 0

    # Rate limiting (spec §52) — payment/refund/payout endpoints.
    payment_rate_limit_per_minute: int = 5
    refund_rate_limit_per_minute: int = 3
    payout_rate_limit_per_minute: int = 3
    withdrawal_rate_limit_per_minute: int = 3

    # Webhook signature verification (spec §11-13) — HMAC-SHA256 over the
    # raw request body. One shared secret is enough while MOCK is the only
    # provider; a real integration would hold one secret per provider.
    payment_webhook_secret: str = "change-me-webhook-secret"
    webhook_timestamp_tolerance_seconds: int = 300

    # --- Phase 18: payment, wallet, escrow & financial system --------------
    # Spec §89 — 0 preserves the pre-Phase-18 instant-release behavior;
    # set >0 for a real post-completion hold window (0-72h per spec).
    escrow_release_delay_hours: int = 0
    payout_max_retries: int = 3
    # Spec §133-134 — how long a payment can sit PENDING/PROCESSING before
    # the verify-pending-payments job actively re-checks it with the
    # provider instead of waiting for a webhook that may never arrive.
    payment_verify_after_seconds: int = 300

    # Admin panel, RBAC & platform management (Phase 11 spec §66, §71).
    # Deliberately shorter-lived than the marketplace user tokens above —
    # back-office sessions warrant tighter expiry.
    admin_access_token_expire_minutes: int = 30
    admin_refresh_token_expire_days: int = 7
    admin_login_rate_limit_per_minute: int = 5
    admin_login_max_failed_attempts: int = 5
    admin_login_lockout_seconds: int = 900

    # Marketplace, search, cart & checkout engine (Phase 12 spec §37, §69-70).
    # Stock reservation: a checkout decrements available_quantity immediately
    # (spec §13/§36) and holds it via a StockReservation row until payment
    # succeeds (-> SOLD) or this many minutes pass with no payment, at which
    # point the release worker puts the quantity back (-> RELEASED).
    stock_reservation_minutes: int = 15

    # Pickup confirmation code — mirrors the driver delivery_code_* settings
    # above, but for the buyer-collects-from-farmer flow (spec §69-70), which
    # has no live dispatch step so a much longer expiry is appropriate.
    pickup_code_length: int = 6
    pickup_code_expire_minutes: int = 1440
    pickup_code_max_attempts: int = 5

    # Search suggestions (spec §6) — how many candidates to return.
    search_suggestions_limit: int = 8

    # Driver marketplace & smart dispatch (Phase 13).
    # Replaces the old hardcoded 3s floor in location_service.py (spec §77).
    driver_location_update_seconds: int = 5
    # A driver who rejects an offer isn't re-offered ANY delivery for this
    # long (spec §28) — distinct from the existing per-request exclusion
    # (a driver never gets re-offered the *same* request twice regardless).
    driver_reject_cooldown_seconds: int = 300
    # Opt-in ranking term (spec §27) — 0.0 keeps today's scoring unchanged;
    # set > 0 to start penalizing drivers who've had many recent offers.
    driver_ranking_weight_fairness: float = 0.0
    driver_offer_accept_rate_limit_per_minute: int = 10
    driver_offer_reject_rate_limit_per_minute: int = 30
    # How long a SEARCHING request may sit exhausted (search_attempts >=
    # DRIVER_SEARCH_MAX_ATTEMPTS) before release_stale_delivery_job marks it
    # FAILED (spec §67-68).
    driver_search_stale_minutes: int = 30

    # Communication, chat, notifications & support (Phase 14).
    chat_message_max_length: int = 2000
    message_edit_window_seconds: int = 300
    max_attachment_size_bytes: int = 5_000_000
    max_support_attachment_size_bytes: int = 10_000_000
    chat_rate_limit_per_minute: int = 30
    # Signed-URL expiry for private message attachments (spec §19).
    attachment_url_expire_seconds: int = 600
    # Presence TTL (spec §89) — how long a user is considered ONLINE after
    # their last WebSocket activity before Redis lets the key expire.
    presence_ttl_seconds: int = 60
    # Support ticket SLA (spec §48), minutes-to-first-response by priority.
    support_sla_urgent_minutes: int = 15
    support_sla_high_minutes: int = 60
    support_sla_normal_minutes: int = 240
    support_sla_low_minutes: int = 1440
    # Password reset / email verification tokens (spec §73-74).
    email_token_expire_minutes: int = 60
    password_reset_rate_limit_per_hour: int = 3
    # Bulk/scheduled notifications (spec §63-68).
    notification_bulk_batch_size: int = 200
    scheduled_notification_poll_seconds: int = 60
    # Notification digest — architecturally present, OFF by default (spec
    # §72: "MVPda: OFF").
    notification_digest_enabled: bool = False

    # Analytics, BI & Business Intelligence (Phase 15).
    platform_timezone: str = "Asia/Tashkent"
    # Dashboard endpoint response cache (spec §83), seconds.
    analytics_cache_ttl_seconds: int = 60
    # How much an order-derived vs ledger-derived daily GMV/revenue figure
    # may differ before FinancialReconciliationService flags a
    # RECONCILIATION_ERROR alert (spec §52) — a few tiyin of rounding drift
    # across many rows is expected, a real divergence is not.
    reconciliation_tolerance_uzs: str = "1.00"
    # Raw analytics_events retention (spec §85) — aggregated daily/hourly
    # metrics tables are kept indefinitely, only the raw event log is
    # pruned.
    analytics_event_retention_months: int = 18
    # Row batch size for chunked CSV/XLSX export generation (spec §98) —
    # keeps memory flat regardless of dataset size instead of building one
    # big in-memory list.
    export_chunk_size: int = 5_000
    # Above this row count, an export always goes through the background
    # job path rather than being generated synchronously inline.
    export_sync_row_limit: int = 2_000
    # Grid cell size for the delivery density heatmap (spec §27).
    heatmap_grid_size_km: float = 5.0
    # How many minutes an evaluated alert rule stays "fired" before it can
    # re-fire on the same condition (avoids an alert spamming every tick).
    alert_recheck_cooldown_minutes: int = 60

    # Smart Dispatch & Dynamic Pricing Engine (Phase 16).
    # Driver ranking — completion_score is new this phase (spec §13-14);
    # existing weights above (distance/rating/acceptance/vehicle_match/
    # idle_time) are kept as-is and NOT renamed to match spec vocabulary
    # (idle_time already serves as the spec's "availability" factor) — only
    # rebalanced so the six terms sum to 1.0 again. See docs/database.md
    # §19.2.
    driver_ranking_weight_completion: float = 0.10
    # Time-of-day surcharge (spec §41) — percentages on top of the
    # dynamic-pricing subtotal, not the legacy flat DeliveryFeeService
    # formula (gated by dynamic_pricing_enabled, see below). Peak/night
    # windows are plain local hour-of-day ranges; no holiday calendar is
    # built (spec's "Holiday: +Z%" is a config hook only — see
    # docs/database.md §19.3 for why).
    peak_hour_surcharge_percent: float = 15.0
    peak_hour_start: int = 7
    peak_hour_end: int = 10
    night_surcharge_percent: float = 10.0
    night_hour_start: int = 22
    night_hour_end: int = 6
    # Demand/supply surge (spec §42-45) — platform-wide (not per-region,
    # unlike Phase 15's read-only regional demand_supply() BI report) ratio
    # of currently SEARCHING/OFFER_SENT requests to currently AVAILABLE
    # drivers, matched against `SurgeRule` rows for a multiplier.
    max_surge_multiplier: float = 1.5
    # Price floor/ceiling (spec §46-47) — applied after every other
    # component, including surge.
    min_delivery_price: float = 15_000
    max_delivery_price: float = 2_000_000
    # No-driver price-adjustment escalation (spec §34) — a delivery
    # request that exhausted every search radius gets its price bumped by
    # this percentage before the next matching round (still gated by the
    # price-freeze rule — see §19.3 — so this only ever fires pre-assignment).
    no_driver_price_bump_percent: float = 10.0
    # Driver payout — surge income is split at a different (lower) share
    # than the base fee by default, since the platform is what absorbed
    # the demand-supply risk (spec §55, §57). Equal to
    # driver_payout_percentage by default, i.e. a no-op split until
    # configured otherwise.
    driver_surge_share_percentage: float = 0.85
    # GPS anomaly detection (spec §79-80) — basic heuristics, no ML.
    gps_max_plausible_speed_kmh: float = 150.0
    gps_min_interval_seconds_for_speed_check: float = 2.0
    # Routing result cache (spec §69) — same pickup+dropoff pair, TTL in
    # Redis.
    routing_cache_ttl_seconds: int = 3600
    # Dispatch feature flags (spec §106) — read live from
    # `feature_flags` via `app.services.feature_flags.is_flag_enabled()`,
    # not from this Settings object (these are just the seeded defaults
    # the Phase 16 migration writes into the `feature_flags` table).
    smart_dispatch_default_enabled: bool = True
    dynamic_pricing_default_enabled: bool = True
    parallel_offers_default_enabled: bool = False
    surge_pricing_default_enabled: bool = True
    # Weight-tier -> required vehicle type (spec §11-12) — a genuine
    # pre-Phase-16 gap: `DeliveryRequest.vehicle_type_required` existed
    # since Phase 8 but nothing ever set it, so every delivery accepted
    # any vehicle type regardless of cargo weight. `vehicle_weight_tier_
    # thresholds` are upper-bound kg cutoffs (ascending); `_types` has one
    # more entry than thresholds — the last type is the catch-all for
    # "heavier than every threshold." Spec's own 0-100/100-500/500-1500/
    # 1500+ example is explicitly "just an example, make it configurable"
    # (§11) — these defaults map it onto this codebase's actual
    # `VehicleType` values (no distinct "heavy truck" exists, so 1500+kg
    # falls to TRUCK same as 500-1500kg).
    vehicle_weight_tier_thresholds: str = "100,500,1500"
    vehicle_weight_tier_types: str = "CAR,MINIVAN,VAN,TRUCK"
    # Post-accept cancellation penalty (spec §76-77) — a genuine gap before
    # this phase: rejecting an offer already had a cooldown
    # (driver_reject_cooldown_seconds), but cancelling *after* accepting
    # had no consequence at all. Reuses the exact same `DriverCooldown`
    # mechanism, triggered once a driver's cancellations in the trailing
    # window reach the threshold.
    driver_cancellation_penalty_threshold: int = 3
    driver_cancellation_penalty_window_hours: int = 24
    driver_cancellation_cooldown_seconds: int = 900
    # Driver quality score (spec §81-83) — a distinct, admin-facing
    # reputation figure from the dispatch-time ranking weights above; sums
    # to 1.0 at these literal spec §82 defaults.
    driver_quality_weight_rating: float = 0.30
    driver_quality_weight_completion: float = 0.25
    driver_quality_weight_acceptance: float = 0.15
    driver_quality_weight_cancellation: float = 0.15
    driver_quality_weight_on_time: float = 0.15

    # --- Phase 17: marketplace, product discovery & B2B ordering engine ---
    low_stock_threshold: float = 10.0
    sku_prefix: str = "AGR"
    invoice_number_prefix: str = "AGR"
    # Tax architecture (spec §99) — a flat configurable rate, 0 by default
    # (most farmer sellers are simplified-taxation-exempt); a real per-
    # region/per-category tax table is a documented non-goal this phase.
    product_tax_rate: float = 0.0
    rfq_quote_default_validity_hours: int = 72
    # Spec §106 — farmer accept timeout; EXPIRED transition is manual-review
    # only this phase (no auto-cancel job wired), see business-logic docs.
    farmer_order_accept_timeout_hours: int = 24
    bulk_import_max_rows: int = 5000
    # Search "best match" score weights (spec §70-71) — sum to 1.0.
    search_score_weight_text: float = 0.40
    search_score_weight_availability: float = 0.20
    search_score_weight_rating: float = 0.15
    search_score_weight_distance: float = 0.15
    search_score_weight_price: float = 0.10
    # Redis TTLs for catalog caching (spec §138-139) — short enough that a
    # stale price/stock display self-heals well within a shopping session.
    category_cache_ttl_seconds: int = 3600
    product_detail_cache_ttl_seconds: int = 120
    search_suggestions_cache_ttl_seconds: int = 300
    popular_products_cache_ttl_seconds: int = 300

    # --- Phase 19: admin panel, analytics, AI & platform intelligence ------
    ai_rate_limit_per_minute: int = 10  # spec §98
    # Short — spec §3/§141 want the dashboard "realtime" and <1s, so this
    # only absorbs repeated polling within a few seconds, never goes stale.
    admin_dashboard_cache_ttl_seconds: int = 15

    # --- Phase 20: production, security, deployment, QA & launch -----------
    search_rate_limit_per_minute: int = 60  # spec §50
    # Defense-in-depth only — signature verification is the real gate.
    webhook_rate_limit_per_minute: int = 120  # spec §50

    # --- Phase 25: driver/logistics dormancy --------------------------------
    # Master switch for the entire driver/delivery marketplace (Phases 8, 9,
    # 13, 16 worth of code — driver registration, offers, dispatch, live
    # tracking, driver payouts). Optom.uz launches as a buyer<->seller
    # marketplace only; nothing here is deleted, only gated off, so setting
    # this to true later re-activates the existing system without a rebuild
    # (see docs/PHASE_25_DRIVER_DORMANCY.md). Defaults to false everywhere,
    # including local/dev, unless an operator explicitly opts in via the
    # DRIVER_LOGISTICS_ENABLED env var — not to be confused with the
    # unrelated, DB-backed per-flag system in app/services/feature_flags.py
    # (SMART_DISPATCH/DYNAMIC_PRICING/...), which only matters once this
    # master switch is already on.
    driver_logistics_enabled: bool = False

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def allowed_hosts_list(self) -> list[str]:
        return [host.strip() for host in self.allowed_hosts.split(",") if host.strip()]

    @property
    def driver_search_radii_km(self) -> list[float]:
        return [float(r.strip()) for r in self.driver_search_radii.split(",") if r.strip()]

    @property
    def driver_search_retry_seconds_list(self) -> list[int]:
        return [int(s.strip()) for s in self.driver_search_retry_seconds.split(",") if s.strip()]

    @property
    def outbox_retry_seconds_list(self) -> list[int]:
        return [int(s.strip()) for s in self.outbox_retry_seconds.split(",") if s.strip()]

    @property
    def vehicle_weight_tier_thresholds_list(self) -> list[float]:
        return [
            float(t.strip()) for t in self.vehicle_weight_tier_thresholds.split(",") if t.strip()
        ]

    @property
    def vehicle_weight_tier_types_list(self) -> list[str]:
        return [t.strip() for t in self.vehicle_weight_tier_types.split(",") if t.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
