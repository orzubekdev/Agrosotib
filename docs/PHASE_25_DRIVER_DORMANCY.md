# PHASE 25 — Driver/Logistics Dormancy

**Status: complete. One config flag, applied at a single centralized dependency, gates the entire driver/delivery marketplace off for launch. No code deleted, no schema changed, no migration added.**

Branch: `phase-25-driver-dormancy`, created from `phase-24-universal-products` (`cdd6d15 feat: add universal product attributes` as the branch point).

**Product decision this phase implements:** Optom.uz launches as a buyer↔seller wholesale marketplace only. Driver/delivery dispatch (built across Phases 8, 9, 13, and 16) stays fully in the codebase and database, dormant behind `DRIVER_LOGISTICS_ENABLED=false`, reactivatable roughly a year later by flipping the flag — no rebuild.

---

## 1. Driver/Logistics Architecture Audit

Before any change, the driver/delivery footprint was mapped across every layer:

- **Models**: `DriverProfile`, `Vehicle`, `VehicleDocument`, `DriverLocation`, `DriverLocationHistory`, `DriverCooldown`, `DriverSession`, `DriverDailyMetric`, `DispatchLog`, `GpsAnomaly`, `DeliveryRequest`, `DriverOffer`, `DriverAssignment`, `PricingRule`, `SurgeRule` — 15 driver/delivery-specific tables, plus driver rows sharing the generic `payouts`/`wallets`/`wallet_transactions` tables.
- **Key structural fact (already true from Phase 21's audit, load-bearing for this phase's design)**: `Order` has **no `driver_id` column at all**. Delivery is a separate, optional 1:1 `DeliveryRequest` joined via a unique FK from `DeliveryRequest.order_id`. `Order.delivery_method` already supports `PICKUP` and `FARMER_DELIVERY` alongside `AGROSOTIB_DRIVER` — the buyer→order→payment→seller flow was already structurally driver-independent; this phase only needed to block the one method that starts a dispatch chain.
- **Services**: `DriverService`, `DriverMatchingService` (dispatch/matching engine), `DriverOfferService`, `DeliveryService`, `DriverSessionService`, `driver_performance_service`, `gps_anomaly_service`, `delivery_fee_service` (used generically for delivery pricing, not driver-only).
- **API routers**: 9 routers entirely driver/delivery-scoped (`driver`, `driver_vehicles`, `driver_offers`, `driver_deliveries`, `driver_current_delivery`, `admin_drivers`, `admin_deliveries`, `admin_dispatch`, `driver_analytics`), plus driver-only endpoints embedded inside otherwise-generic routers (`buyer_orders.py`'s driver-location/price-breakdown/retry-driver-search, `payouts.py`'s driver payout routes, `wallets.py`'s driver wallet route), plus driver-only endpoints embedded inside two admin routers built for Phase 15/16 analytics/pricing (`admin_analytics.py`, `admin_pricing.py`) and one dedicated admin realtime dashboard (`tracking.py`'s `admin_realtime_router`).
- **Background jobs**: 6 Celery tasks (`offer_expiration_job`, `driver_search_retry_job`, `location_cleanup_job`, `delivery_sla_check_job`, `delivery_reminders_job`, `release_stale_delivery_job`).
- **Realtime**: WebSocket `"driver:"` and `"delivery:"` channel subscriptions (`websocket_service.py`).
- **Frontend**: `/driver/*` route group (Flutter-app-style driver dashboard), buyer checkout's `AGROSOTIB_DRIVER` delivery option, buyer/seller order-detail pages' live map/driver-chat UI, signup role picker's `DRIVER` option.
- **Admin**: `/drivers`, `/deliveries` pages and nav links, dashboard driver stat cards, analytics Drivers/Logistics/Leaderboard tabs, global search's driver result group.
- **Mobile**: confirmed still exactly `mobile/lib/main.dart`, a 38-line placeholder scaffold — no driver integration exists to gate.

### Component classification

| Component | Classification | Notes |
|---|---|---|
| `driver`, `driver_vehicles`, `driver_offers`, `driver_deliveries`, `driver_current_delivery`, `admin_drivers`, `admin_deliveries`, `admin_dispatch`, `driver_analytics` routers | **KEEP BUT DISABLED** | Gated whole-router via `include_router(..., dependencies=[Depends(require_driver_logistics_enabled)])` |
| `admin_realtime_router` (`GET /admin/realtime`) | **KEEP BUT DISABLED** | Predominantly a driver-dispatch monitoring dashboard; gated whole-router rather than reshaping its response schema for two generic fields |
| Driver-only routes inside `buyer_orders.py`, `payouts.py`, `wallets.py`, `admin_analytics.py`, `admin_pricing.py` | **KEEP BUT DISABLED** | Gated per-endpoint via `dependencies=[Depends(require_driver_logistics_enabled)]` on the individual route decorator, since these routers also serve non-driver traffic |
| `checkout_service.checkout()` — `AGROSOTIB_DRIVER` path | **KEEP BUT DISABLED** | Rejected at the single checkout choke point; `PICKUP`/`FARMER_DELIVERY` unaffected |
| `order_service.mark_ready()` — `AGROSOTIB_DRIVER` branch | **KEEP BUT DISABLED** | See §9 — closes a gap where a pre-existing driver-delivery order could still trigger live dispatch |
| 6 Celery driver/delivery jobs | **KEEP BUT DISABLED** | Early-return guard, no-op while off |
| WebSocket `"driver:"`/`"delivery:"` channels | **KEEP BUT DISABLED** | Denied in `can_subscribe()` for every caller, admins included |
| `DRIVER` in signup role picker / `/auth/roles` | **KEEP BUT DISABLED** | `selectable_roles()` excludes it while off |
| All driver/delivery DB models, tables, repositories | **KEEP ACTIVE** | Pure data layer — only reachable through the gated surfaces above; nothing dropped or altered |
| `delivery_fee_service.py`, `PricingRule`/`SurgeRule` CRUD, the plain price simulator | **KEEP ACTIVE** | Order-independent pricing formula, usable regardless of driver dormancy |
| `daily_entity_metrics_job` (driver metrics rollup) | **KEEP ACTIVE** | Aggregates historical/zero activity only, no live side effects, no new UI surface |
| `admin_service.dashboard()`'s `total_drivers` (role-assignment count) | **KEEP ACTIVE** | Harmless historical headcount, same treatment as `total_farmers`/`total_buyers` |
| `admin_service.dashboard()`'s `active_drivers`/`active_deliveries`/`today_deliveries` | **REMOVE FROM UI** (backend) | Zeroed server-side while off (§9); corresponding admin stat cards hidden client-side |
| `admin_service.search()`'s driver results | **REMOVE FROM UI** (backend) | Empty list server-side while off (§9); frontend needed no change since it already only renders non-empty groups |
| Admin analytics "Drivers"/"Logistics"/"Reyting" (leaderboard) tabs, dashboard driver stat cards | **REMOVE FROM UI** | Hidden client-side (§7) |
| `/driver/*` frontend route group, checkout's driver delivery option, login page's `DRIVER` role option | **REMOVE FROM UI** | Hidden client-side (§6) |
| Buyer/seller order-detail pages' `LiveMap`/driver-info block | **already unreachable** | Backed entirely by the now-gated `driver-location`/`retry-driver-search` endpoints — never populates for any order once those 404 |
| Farmer order-detail page's driver-chat button (historical orders only) | **LEGACY-UNUSED, not closed off** | Deliberate scope decision — see §14 |
| Admin's `/drivers`, `/deliveries` page routes (direct-URL only, nav already hidden) | **LEGACY-UNUSED** | Backing API calls 404; pages would render broken/empty, not leak data |
| Mobile app | **N/A** | No driver integration exists |

## 2. The Feature Flag

One boolean, added to the existing `pydantic-settings` `Settings` class — the same mechanism already used for `jwt_secret_key`, `otp_provider`, etc. No new config framework, no DB-backed flag (the existing `app/services/feature_flags.py` system was considered and rejected — it's fail-open, meant for fine-grained toggles *within* an already-active driver system, not a master kill-switch).

```python
# backend/app/core/config.py
driver_logistics_enabled: bool = False
```

```
# backend/.env.example
DRIVER_LOGISTICS_ENABLED=false
```

Frontend/admin mirror it via Next.js's own build-time env mechanism (`NEXT_PUBLIC_DRIVER_LOGISTICS_ENABLED`), reusing the exact pattern already used for `NEXT_PUBLIC_API_URL` — `frontend/lib/featureFlags.ts` and `admin/lib/featureFlags.ts` each export `isDriverLogisticsEnabled()`. This only controls what the UI *shows*; the backend enforces the real gate.

**Default is `false` everywhere, including local/dev** — an operator must explicitly opt in.

## 3. Backend Gating — the Centralized Dependency

One function, `require_driver_logistics_enabled()` in `app/core/dependencies.py`:

```python
def require_driver_logistics_enabled() -> None:
    if not get_settings().driver_logistics_enabled:
        raise DriverLogisticsDisabledError("Driver/logistics is not available")
```

It takes no `user` parameter and has no auth sub-dependency of its own, so it resolves — and can 404 — before any role check runs. An unauthenticated caller, a buyer, a seller, and an admin all get the identical response.

Applied two ways, depending on the router's shape:
- **Whole-router gate**: `include_router(driver_router, dependencies=[Depends(require_driver_logistics_enabled)])` for the 10 routers that are entirely driver/delivery-scoped (9 in `router.py` + `admin_realtime_router`).
- **Per-endpoint gate**: `dependencies=[Depends(require_driver_logistics_enabled)]` on the individual `@router.get/post(...)` decorator, for driver-only routes embedded inside otherwise-generic routers: `buyer_orders.py` (driver-location, price-breakdown, retry-driver-search), `payouts.py` (driver payout request/list), `wallets.py` (driver wallet), `admin_analytics.py` (11 driver/delivery-dispatch analytics endpoints), `admin_pricing.py` (the dispatch simulator only — the price-only simulator and pricing-rule CRUD stay active).

## 4. API Behavior

Every gated route returns **404**, not 403, with the error envelope `{"success": false, "error": {"code": "DRIVER_LOGISTICS_DISABLED", "message": "..."}}` — chosen over 403 because the route isn't "forbidden to you," it isn't live yet, and 404 avoids confirming the route's existence to a prober. Verified for: unauthenticated callers, buyers, sellers, admins, and an already-registered driver account.

## 5. Database Strategy

**No new migration.** This phase is a pure application-code/config change. Confirmed via `alembic heads` (single head, unchanged from Phase 24: `a2c4e6b8d0f2`) and `git status --short backend/alembic/` (empty). No table dropped, no column removed, no data touched.

## 6. Frontend Behavior

- `frontend/lib/featureFlags.ts` (new) — `isDriverLogisticsEnabled()` reads `NEXT_PUBLIC_DRIVER_LOGISTICS_ENABLED`.
- `app/login/page.tsx` — signup role picker omits `DRIVER` while off.
- `app/driver/layout.tsx` — redirects away from any `/driver/*` page while off (a convenience for an old driver-role session; the backend rejects every `/driver/*` call regardless).
- `app/buyer/checkout/page.tsx` — `AGROSOTIB_DRIVER` omitted from the delivery-method picker; `PICKUP`/`FARMER_DELIVERY` unaffected. `AGROSOTIB_DRIVER` itself stays a valid `DeliveryMethod` value in the type/enum — only its *selectability* is gated.
- Buyer/seller order-detail pages' `LiveMap`/driver-info blocks were **not** additionally guarded — deliberate scope decision (§14): since checkout now blocks all new driver-delivery orders, these blocks' existing conditional rendering (already gated on the order's own `delivery_method`/`status`) naturally never activates for any new order once the backing driver-location/retry endpoints 404.

## 7. Admin Behavior

- `admin/lib/featureFlags.ts` (new) — mirrors the frontend reader.
- `components/Sidebar.tsx` — "Drivers"/"Deliveries" nav links hidden while off.
- `app/(shell)/dashboard/page.tsx` — the "Yetkazishlar" (today's deliveries) card and the whole "Faol" (active drivers/deliveries) section hidden while off (their backing fields are now always 0 — see §9).
- `app/(shell)/analytics/page.tsx` — "Haydovchilar" (Drivers), "Logistika" (Logistics), and "Reyting" (leaderboard) tabs hidden while off; the Overview tab's "Faol haydovchilar" stat card hidden too.
- `app/(shell)/layout.tsx`'s global search dropdown needed no frontend change — its driver result group only renders when the API returns non-empty results, and the API now returns an empty list while off (§9).
- Admin's `/drivers`, `/deliveries`, `/drivers/[id]/performance` page routes still exist and are directly navigable by URL (nav-only hide) — their backing API calls now 404, so they'd render broken/empty rather than leak data. Lower priority than the surfaces above since no data is actually exposed.
- `reports/page.tsx`'s `delivery_report`/`driver_report` report-type options and the regions table's `drivers_count` column were left as-is — lower-severity, backed by the still-active generic finance-report endpoint (owner-type-agnostic, same precedent as the payouts endpoints), not a live-dispatch leak.

## 8. Mobile Behavior

No change. `mobile/lib/main.dart` remains a 38-line placeholder scaffold with no driver integration — reconfirmed for the fourth phase in a row.

## 9. Backend Gaps Found and Closed During Verification

A dedicated repository sweep (grepping every backend service/route for `driver`/`delivery`/`logistics`/`tracking`/`payout` outside the already-gated surfaces) found five real gaps where driver/delivery data or dispatch logic remained reachable even with the flag off. All five were closed:

1. **`order_service.mark_ready()`** — checkout blocks *new* `AGROSOTIB_DRIVER` orders, but this method had no flag check at all, so a **pre-existing** order (created before the flag was disabled) could still have its farmer mark it ready and trigger a real `DriverMatchingService.find_and_offer()` call — live matching, real offers, a real notification. Fixed: the `AGROSOTIB_DRIVER` branch now only transitions to `DRIVER_SEARCHING`/calls the matching engine when the flag is on; otherwise the order just stays at `READY_FOR_PICKUP`. Covered by `test_mark_ready_does_not_start_driver_search_for_a_pre_existing_driver_order`.
2. **`admin_analytics.py`** — 11 driver/delivery-dispatch analytics endpoints (`/drivers`, `/logistics`, `/deliveries`, `/leaderboard/drivers`, `/demand-supply`, `/heatmap`, `/driver-supply-map`, `/dispatch`, `/price-distribution`, `/distance-distribution`, `/time-distribution`) were on a router mixed with generic marketplace analytics and had no gate. Fixed: each gained `dependencies=[_driver_gate]` individually; the generic endpoints on the same router (`/sales`, `/users`, `/products`, etc.) are untouched.
3. **`admin_pricing.py`**'s `POST /simulate-dispatch` — reads live driver rows for ranking, ungated. Fixed: gated individually; the price-only simulator and pricing-rule CRUD stay active (order-independent pricing formula).
4. **`tracking.py`'s `admin_realtime_router`** (`GET /admin/realtime`) — a driver-dispatch monitoring dashboard (`drivers_online`, `drivers_busy`, `searching_deliveries`, alongside two generic fields), ungated. Fixed: gated whole-router (see §3).
5. **`admin_service.dashboard()`/`search()`** — `active_drivers`, `active_deliveries`, `today_deliveries` and the driver search-result group were unconditionally live. Fixed: all three dashboard fields return `0` and the search's `drivers` list returns `[]` while the flag is off; `total_drivers` (a harmless historical role-assignment count) was left as-is.

All five are covered by new tests in `test_phase25_driver_dormancy.py` (parametrized 404 checks for #2–#4, dedicated tests for #1 and #5).

## 10. Notifications

Driver-facing notifications (`NEW_DRIVER_JOB`, `OFFER_EXPIRED`, `OFFER_CANCELLED`, `DELIVERY_DELAY_WARNING`, `DRIVER_SEARCHING`) are emitted only from code paths that are now either gated (the driver routers/endpoints, the 6 Celery jobs) or flag-checked directly (`checkout_service`, and — after the §9 fix — `order_service.mark_ready`). No standing notification trigger remains reachable while the flag is off.

## 11. Live Tracking

WebSocket `"driver:"` and `"delivery:"` channel subscriptions are denied in `websocket_service.can_subscribe()` for every caller, including admins — the check runs before the admin bypass branch for other channel kinds. `"order:"` channel subscriptions (buyer/seller order tracking, order-generic) are untouched.

## 12. Payouts

`POST /driver/payouts` and `GET /driver/payouts` are gated. Generic, owner-type-agnostic endpoints (`GET /admin/payouts` and its action endpoints, `GET /admin/wallets`, `GET /farmer/wallet`, `GET /buyer/wallet`) are left active — they serve non-driver payouts/wallets too and don't assume a live driver system.

## 13. Security

- 404 (not 403) chosen deliberately so the response carries no information about whether a route exists, separate from any auth/role signal.
- The gate has no auth dependency of its own, so it fires identically for unauthenticated callers, wrong-role callers, and even an actual driver account — nobody learns more than "not available" from this layer.
- No new auth system, no new permission model — reuses the existing `Depends()` dependency-injection pattern throughout.

## 14. Deliberate Scope Decisions (Not Fixed This Phase)

- **Farmer order-detail page's driver-chat button** (`frontend/app/farmer/orders/[id]/page.tsx`) — for a *new* order this is already unreachable (no delivery can ever get an assigned driver again once checkout blocks the method), but for a **historical** order that already had an assigned driver before the flag flipped, the chat's generic `POST /conversations` endpoint isn't flag-checked, so the REST send/list calls remain technically postable (the WebSocket "delivery:" channel push is correctly denied). Low real-world impact given a brand-new marketplace launch has zero historical driver-assigned orders; flagged here rather than fixed, matching this project's established pattern of documenting rather than chasing every low-value edge case.
- **Admin's `reports/page.tsx`** delivery/driver report-type options and the regions table's `drivers_count` column — backed by the still-active, owner-type-agnostic finance-report endpoint; left as-is (§7).
- **Admin's `/drivers`, `/deliveries`, `/drivers/[id]/performance` page routes** — reachable by direct URL (nav-only hide); their backing API calls 404, so no data leaks, just a broken page. Lower priority than surfaces that were actually reachable and functional.

## 15. Tests

`backend/tests/test_phase25_driver_dormancy.py` (40 tests) — structured exactly along the phase's own checklist:

- **FLAG OFF — driver endpoints unavailable**: a parametrized 404 check across 17 (method, path) pairs spanning all gated routers/endpoints (including the 5 gaps closed in §9), for unauthenticated, buyer, seller, admin, and even an actual driver account.
- **FLAG OFF — driver registration unavailable**: `selectable_roles()`, `SelectRoleRequest` validation, `/auth/roles`.
- **FLAG OFF — delivery assignment / order system doesn't need a driver**: checkout rejects `AGROSOTIB_DRIVER`, pickup checkout still works (service-level and full HTTP round-trip), WebSocket driver/delivery channels denied (including for admins), `mark_ready` doesn't start dispatch for a pre-existing driver order, admin dashboard/search omit driver figures.
- **FLAG OFF — driver payouts unavailable**: `POST /driver/payouts` 404s.
- **NORMAL MARKETPLACE**: sellers can still create products, buyers can still check out over HTTP, farmer/admin-products endpoints unaffected.
- **FLAG ON — existing driver system still works, no rebuild needed**: a driver endpoint returns 200, `DRIVER` becomes selectable again, the driver WebSocket channel is allowed again.

Every pre-existing test that exercised driver functionality (and now correctly fails against the new default-off flag) was updated to opt in via a shared `driver_logistics_enabled` pytest fixture — `pytestmark = pytest.mark.usefixtures(...)` at module level for 10 fully driver-focused test files, and per-test `@pytest.mark.usefixtures(...)` for 5 mixed files where only some tests needed it.

**Verified against live Postgres (Docker), before/after comparison against the pre-Phase-25 baseline**: the baseline run (branch `phase-25-driver-dormancy` reverted to its pre-Phase-25 parent commit, same test database) produced **49 failed, 1 error, 984 passed** — all pre-existing, unrelated to this phase (confirmed by re-running representative failures against both the baseline and this phase's code and getting byte-identical failure reasons: an `analytics_events` foreign-key bug, a `reason`-required validation gap in admin reassignment, and others predating this phase). This phase's final run produced **49 failed, 1 error, 1024 passed** — the *exact same* 49 failing test names, plus the 40 new Phase 25 tests all passing. Zero regressions.

## 16. Full Health Check Results

- `python -m compileall app tests` — clean.
- `ruff check app tests` — all checks passed.
- `black --check app tests` — 587 files unchanged.
- `pytest tests -k pure` — 156 passed.
- `alembic heads` — single head (`a2c4e6b8d0f2`), unchanged from Phase 24.
- `frontend`: `npx tsc --noEmit` clean, `npm run lint` clean.
- `admin`: `npx tsc --noEmit` clean, `npm run lint` clean.
- `mobile`: no changes; still an empty scaffold.

## 17. Reactivation Procedure (~1 Year Later)

1. Set `DRIVER_LOGISTICS_ENABLED=true` (backend) and `NEXT_PUBLIC_DRIVER_LOGISTICS_ENABLED=true` (frontend/admin) in the deployment environment. No code deploy required beyond a config change and a frontend/admin rebuild (Next.js inlines `NEXT_PUBLIC_*` at build time).
2. Every gated router, endpoint, Celery job, WebSocket channel, and UI surface immediately resumes working — nothing was deleted, so there is nothing to rebuild.
3. Recommended: audit any orders placed with `delivery_method=AGROSOTIB_DRIVER` during the dormant window (there should be none, since checkout blocked them) before re-enabling, and confirm driver accounts created before dormancy still pass `VerificationStatus` checks as expected.

---

PHASE 25 COMPLETE — DRIVER LOGISTICS SAFELY DISABLED FOR INITIAL LAUNCH
