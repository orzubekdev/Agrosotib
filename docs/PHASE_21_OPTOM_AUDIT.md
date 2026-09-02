# PHASE 21 — Optom.uz Full Project Audit

**Status: AUDIT ONLY. No destructive changes were made. No refactor was performed.**

Branch: `phase-21-optom-audit` (checked out from a clean `main`, 1 commit ahead of `origin/main`, working tree was clean before this phase started — no uncommitted user work existed or was touched).

Scope: assess the existing Agrosotib codebase (agriculture B2B marketplace: farmer/buyer/driver) for repositioning into **Optom.uz**, a general-purpose wholesale marketplace, MVP = **BUYER + SELLER + ADMIN only** (no driver/delivery/logistics in the initial product — deferred ~1 year post-launch).

---

## 1. Current Architecture

- **Backend**: FastAPI (Python 3.12) at `backend/app/`, organized as `models/` (82 files, ~100 tables) → `repositories/` (~63 files) → `services/` (~90 files) → `api/v1/` (90 router files, mounted under `/api/v1` in `app/api/v1/router.py`). Cross-cutting: `app/core/` (config, security, permissions, redis, celery, websocket manager), `app/workers/` (16 job bodies) + `app/jobs/tasks.py` (Celery task wrappers).
- **Database**: PostgreSQL 16 with PostGIS + `pg_trgm` extensions (`infra/postgres/init.sql`), accessed via SQLAlchemy 2.0 + Alembic (20 linear migrations, no branches, zero destructive `drop_table`/`drop_column` in history).
- **Cache/queue**: Redis 7 — multi-purpose (rate limiting, OTP storage, Celery broker/result backend, search/detail caching, presence, WebSocket pub/sub coordination).
- **Background jobs**: Celery is fully wired (app, beat schedule with 25 periodic tasks, 16 worker modules) but **is explicitly documented in its own source as never having been run against a live worker in this environment** — architecture-complete, operationally unverified. No `celery worker`/`celery beat` service exists in `infra/docker-compose.yml`.
- **Realtime**: WebSockets are a real, working implementation (`app/core/ws_manager.py`, `/ws` routes) used for driver offers and order/delivery tracking.
- **Frontend** (buyer/seller/driver web app): Next.js 14 (App Router) + React 18 + Tailwind, at `frontend/`. No state-management or data-fetching library — hand-written `fetch` wrapper (`lib/api.ts`) and a manual-reconnect WebSocket hook (`lib/ws.ts`).
- **Admin panel**: Next.js 14 + React 18 + Tailwind + Recharts, at `admin/`. Same hand-written fetch-based API layer, no codegen from the backend's OpenAPI schema.
- **Mobile**: Flutter, at `mobile/`. **Scaffold only** — `lib/main.dart` is a single placeholder screen ("Loyiha Phase 1 — Project setup bosqichida"); `features/`, `models/`, `services/`, `widgets/`, `core/` directories all exist but are empty. No Android/iOS/test folders. Effectively unstarted.
- **Infra**: Docker Compose (`infra/docker-compose.yml`) — 6 services: postgres (PostGIS image), redis, backend, frontend, admin, nginx. Nginx has a dev config (HTTP, port 80) and a separate prod config (TLS, HSTS, `/health`/`/ready` proxied). Backend has a dev `Dockerfile` and a proper multi-stage `Dockerfile.prod`; **frontend and admin only have dev Dockerfiles** (`npm run dev`, no production build, no non-root user) — no prod variant exists for either.
- **CI/CD**: one GitHub Actions workflow (`.github/workflows/ci.yml`): lint (ruff/black/eslint) → pure unit tests → integration tests (real Postgres+Redis services, full pytest + `alembic upgrade head`) → security scan (gitleaks, pip-audit, npm audit) → build (backend prod image only) → deploy-staging/smoke-test/deploy-production, where the deploy stages are **placeholder `echo "TODO"` steps that have never actually executed** (no GitHub remote configured in this environment, per the workflow's own header comment).

**Assessment**: this is a well-structured, deliberately-documented monolith-per-surface architecture (one FastAPI service, three separate frontends). It is not over-engineered at the infrastructure level — no microservices, no message broker beyond Redis/Celery, no needless abstraction layers. The complexity that exists is almost entirely **domain complexity** (driver/logistics, analytics/BI, experiments, risk scoring) layered on top of a otherwise-simple CRUD+auth+orders core.

---

## 2. Current Technologies

Every external integration seam in this codebase (payments, OTP/SMS, push/email/telegram notifications, S3 storage, AI) is a **deliberately documented mock/stub**, not an oversight — each has a docstring naming itself as "the seam a real integration replaces." This matters for Optom.uz: nothing here is tied to an agriculture-specific vendor, so none of these integrations block the repositioning; conversely, none of them are launch-ready regardless of branding.

| Area | Real or Mock? | Detail |
|---|---|---|
| Payments | **Mock only** | `PaymentProvider` Protocol, single impl `MockPaymentProvider`. No Click/Payme/Uzcard/Humo integration exists yet. |
| OTP | **Mock/dev only** | `ConsoleOtpProvider` logs the code; `SmsOtpProvider` raises `NotImplementedError`. |
| Push/Email/SMS/Telegram notifications | **Mock** | `_MockChannelProvider` subclasses log intent, report success. Only **in-app** notifications are real (DB-backed). |
| Object storage | **Local disk only** | `LocalStorageBackend` writes under `MEDIA_ROOT`, served via `/media`. `S3StorageBackend` raises `NotImplementedError` on every method despite `S3_*` config vars existing. |
| AI ("assistant", forecasting, price intelligence) | **Rule-based fallback only** | `RuleBasedFallbackProvider` is the only implementation; no LLM/ML API key configured anywhere. By design per the phase spec. |
| Search | **Postgres only** | No Elasticsearch/Meilisearch/Algolia. `TSVECTOR` generated column + `pg_trgm`, SQL filtering. Adequate for MVP scale. |
| Maps/geolocation (GeoAlchemy2 + PostGIS) | **Real, actively used** | `Geography(POINT)` columns + `ST_Distance`/`ST_DWithin` power nearest-driver search. Currently justified mainly by driver dispatch + farm location. |
| Analytics/Experiments (A/B testing) | **Unwired** | `experiment_service.py` + admin CRUD exist; grep confirms **zero call sites** read a live assignment to change behavior anywhere in the app. Architecture-only. |
| Monitoring (Sentry/Prometheus/OTel/Datadog) | **None** | Zero references anywhere in the codebase. Self-rolled DB-based health worker only. |
| Celery/background jobs | **Wired, never run live** | Full beat schedule (25 tasks), no docker-compose worker service, no live-run verification in this environment. |

### 3. Technology Keep/Remove/Defer Table

| Technology | Current Usage | Required for MVP? | Keep/Remove/Defer | Reason |
|---|---|---|---|---|
| FastAPI | Core backend framework | Yes | **Keep** | No reason to change; well-used, no bloat. |
| PostgreSQL | Primary datastore | Yes | **Keep** | Correct choice for a transactional marketplace. |
| PostGIS / GeoAlchemy2 | Nearest-driver search, farm/address geo columns | Partial | **Keep (reduced usage)** | Still useful for pickup-point/warehouse location and buyer distance-based sorting in a general marketplace, even without live driver dispatch. Don't remove the extension; just stop requiring geo data for non-logistics flows. |
| Redis | Rate limiting, OTP, cache, Celery broker, WS pub/sub | Yes | **Keep** | Genuinely multi-purpose and load-bearing; removing it would require reimplementing rate limiting and OTP storage. |
| Celery | Background jobs (outbox, SLA sweeps, analytics rollups, driver dispatch retries) | Partial | **Keep core, defer driver-specific tasks** | Outbox processing and payment-timeout checks are MVP-relevant; driver-dispatch-retry/delivery-SLA tasks are logistics-scoped and dormant along with the rest of that subsystem. |
| Docker / Docker Compose | Local + prod topology | Yes | **Keep** | Working, minimal, appropriately scoped (6 services, no needless split). |
| Nginx | Reverse proxy, TLS termination (prod) | Yes | **Keep** | Lightweight, already generic (routes by path prefix, not by domain-specific rules). |
| Next.js / React (frontend + admin) | Both web apps | Yes | **Keep** | Already the right size (no state-management library bloat); needs a production Dockerfile, not a framework change. |
| Flutter (mobile) | Unstarted scaffold | No, not for initial MVP | **Defer** | Zero real code exists. Building it is a separate, later effort — don't invest here until web MVP is proven. |
| WebSockets | Order/delivery tracking, driver offers | Partial | **Keep core, defer driver-specific channels** | Order-status push notifications are useful generally; driver-offer channels are logistics-scoped. |
| Payment integration (mock) | Checkout | Yes (needs a REAL provider) | **Keep seam, implement later** | The `PaymentProvider` Protocol is correctly abstracted — swap in a real Uzbek payment gateway in a future phase, don't rearchitect. |
| AI provider (rule-based stub) | `/ai` assistant endpoint | No | **Defer** | Not MVP-critical; already isolated behind one seam, zero risk to disable/hide. |
| Experiments/A-B testing | Admin CRUD, unused elsewhere | No | **Defer** | Confirmed unwired to any real traffic — safe to leave dormant or drop from MVP scope entirely. |
| Analytics/BI (daily/hourly rollups, dashboards) | Admin analytics, 8+ metric-rollup tables | Partial | **Defer non-essential parts** | Basic order/GMV counts are useful; the full per-role rollup engine (buyer/farmer/driver/region daily metrics) is more than an MVP admin needs. |
| Object storage (local disk) | Product images, documents | Yes | **Keep as-is for MVP** | Local disk is fine pre-scale; S3 backend is a stub — implement when actually needed, not before. |
| Monitoring/observability | None | Should add before real launch | **Defer to hardening phase** | Not a blocker for an audit/refactor-planning phase, but flagged as a real gap for Phase 26. |

---

## 4. Current Functionality — Keep / Modify / Defer / Remove

### KEEP
- Auth (OTP-based phone login, JWT access/refresh, session management, role selection flow)
- Buyer: browse/search/filter products, cart, checkout, order history, addresses, favorites, reviews
- Seller (currently "Farmer"): product CRUD, order management, basic dashboard/wallet
- Product catalog: categories (already a flexible self-referencing table), product images, price tiers
- Notifications (in-app; channel prefs)
- Admin: users, sellers, products, categories, orders, payments/transactions, complaints, settings
- Wallet/ledger/payout skeleton (needed regardless of vertical — money movement between buyer/seller/platform)
- Support tickets, complaints, disputes, refunds (already generic — not agriculture-specific)

### MODIFY
- **Role naming**: `FARMER` → generic `SELLER` (role enum, model/table names, API prefixes, frontend route folder, admin nav label) — mechanical but broad; see §19 (Phase 23).
- **Product model**: make `harvest_date`/`expiry_date`/`quality_grade`/`origin_region` optional/category-conditional instead of implicit-agriculture assumptions; add a generic JSONB `attributes` column for category-specific specs — see §12.
- **Seller onboarding**: `FarmerProfile`/`Farm` concept needs to become a generic seller business profile (name, location, verification docs) without requiring a literal "farm."
- **Admin nav labels**: "Farmers" → "Sellers"; "Payments" section could be relabeled/reorganized toward "Transactions" per target nav.
- **Buyer/seller flows**: add a first-class `/categories` index page (currently category browsing is a filter inside the product list, not its own step); add a distinct "Sales" view for sellers (currently folded into `analytics`).

### DEFER (post-MVP, ~1 year — driver/logistics)
- Driver profiles, vehicle management, driver verification/performance
- Delivery request → offer → assignment → GPS tracking → proof-of-delivery pipeline
- Driver earnings/payout, dispatch logs, GPS anomaly detection, delivery SLA monitoring
- Driver-specific admin pages (Drivers, Deliveries, driver/logistics tabs inside Analytics/Reports)
- Driver-specific mobile app section (moot — nothing built yet)
- Smart dispatch / dynamic pricing / surge pricing (logistics-dependent)
- A/B testing/experiments engine (unwired regardless)
- Full analytics/BI rollup engine beyond basic admin dashboard numbers
- Announcements, scheduled reports, alert-rule engine (nice-to-have admin ops tooling, not core marketplace function)
- Real AI assistant integration
- Mobile app build-out

### REMOVE
Nothing found that is obsolete, duplicated, or dangerous enough to warrant outright removal at this stage. The codebase is unusually clean (see §16) — no dead code clusters, no unused dependencies, no duplicated subsystems found. Everything currently flagged as "unnecessary for MVP" is classified DEFER, not REMOVE, because it is dormant and cheap to leave in place rather than risky to rip out. The one candidate for eventual removal (not now) is the Experiments/A-B testing subsystem if the product decision is made to never use it — but that's a product call, not a code-quality one.

---

## 5. Functionality Table

| Feature | Keep/Modify/Defer/Remove | Reason |
|---|---|---|
| OTP auth, JWT sessions | Keep | Core, role-agnostic, already generic |
| Product catalog + categories | Modify | Needs generic attributes (JSONB) + optional agri fields |
| Cart / checkout | Keep | Already generic |
| Orders (buyer+seller sides) | Modify | `OrderStatus` enum has driver-lifecycle values interleaved — needs those made unreachable/hidden, not removed from schema |
| Seller ("Farmer") profile | Modify | Rename + generalize away from literal "farm" concept |
| Driver profile/vehicle/matching/dispatch | Defer | Explicit 1-year deferral per product decision |
| Delivery request/offer/assignment/tracking | Defer | Same |
| Payments (mock provider) | Keep (implement real gateway later) | Correct abstraction already in place |
| Wallet/ledger/payout | Keep | Needed for both buyer refunds and seller payouts regardless of vertical |
| Escrow/dispute | Keep | Generic buyer-protection mechanism, useful for wholesale trade trust |
| Reviews/ratings | Keep | Generic |
| Notifications (in-app) | Keep | Real implementation; other channels stay mocked until needed |
| Admin RBAC (6 roles) | Modify | `LOGISTICS_MANAGER` role becomes unused under MVP scope — leave defined, don't grant/staff it |
| Analytics/BI engine | Defer (keep basic dashboard) | Full rollup engine is more than MVP admin needs |
| Experiments/A-B testing | Defer | Unwired to any real traffic |
| Support tickets / complaints | Keep | Already generic |
| RFQ/Quote (B2B negotiation) | Keep | Directly useful for a wholesale marketplace, arguably MORE relevant to Optom.uz than to a farmer app |
| Recurring orders | Keep | Generic, useful for B2B repeat purchasing |
| AI assistant | Defer | Rule-based stub only, not MVP-critical |

---

## 6. Driver/Logistics Dependency Map

**Complete inventory, classified `DEFERRED — POST-LAUNCH FUTURE PHASE`. Nothing below should be deleted now.**

- **Models**: `driver.py` (DriverProfile, Vehicle, VehicleDocument, DriverLocation), `delivery.py` (DeliveryRequest, DriverOffer, DriverAssignment), `dispatch_log.py`, `driver_cooldown.py`, `driver_daily_metric.py`, `driver_location_history.py`, `driver_session.py`, `gps_anomaly.py`
- **Services**: `delivery_fee_service.py`, `delivery_pricing_service.py`, `delivery_service.py`, `driver_earnings_service.py`, `driver_matching_service.py`, `driver_offer_service.py`, `driver_performance_service.py`, `driver_quality_service.py`, `driver_service.py`, `driver_session_service.py`, `eta_service.py`, `gps_anomaly_service.py`, `routing_service.py`, `vehicle_matching.py`, `vehicle_service.py`
- **Repositories**: `delivery_repository.py`, `dispatch_log_repository.py`, `driver_cooldown_repository.py`, `driver_repository.py`, `driver_session_repository.py`, `vehicle_repository.py`
- **API routes**: `admin_dispatch.py`, `admin_drivers.py` (+ `deliveries_router`), `driver.py`, `driver_analytics.py`, `driver_deliveries.py`, `driver_offers.py`, `driver_vehicles.py`, `tracking.py` (shared with buyer, driver-populated)
- **Background jobs**: `delivery_sla_worker.py`, `location_cleanup_worker.py`, `stale_delivery_worker.py`, plus 6 Celery-scheduled tasks (`offer_expiration_job`, `driver_search_retry_job`, `location_cleanup_job`, `delivery_sla_check_job`, `delivery_reminders_job`, `release_stale_delivery_job`)
- **Frontend pages** (`frontend/app/driver/`): dashboard, profile, offers, deliveries (list+detail), vehicles, wallet, earnings — 9 full pages. Plus shared components used from buyer/seller pages: `LiveMap.tsx`, `DeliveryChat.tsx`, and driver-location polling inside `buyer/orders/[id]/page.tsx`.
- **Admin pages** (`admin/app/(shell)/`): `drivers/` (list + performance detail), `deliveries/` (list + reassignment flow), plus dedicated Driver/Logistics tabs inside `analytics/` and `driver_report`/`delivery_report` types inside `reports/`.
- **Database tables**: `driver_profiles`, `vehicles`, `vehicle_documents`, `driver_locations`, `delivery_requests`, `driver_offers`, `driver_assignments`, `driver_cooldowns`, `driver_daily_metrics`, `driver_location_history`, `driver_sessions`, `gps_anomalies`, `dispatch_logs` — 13 tables.
- **Migrations**: 4 of 20 are driver/logistics-specific by name (`driver_logistics_engine`, `driver_marketplace_smart_dispatch`, `smart_dispatch_dynamic_pricing`, `delivery_proof_of_delivery`).
- **Docker/infra**: no dedicated infra service — driver code runs inside the same backend container as everything else, so there is nothing to un-deploy at the infra level.
- **Configuration**: `NEXT_PUBLIC_MAP_TILE_URL` (frontend env), `DRIVER_PAYOUT_PERCENTAGE` (backend env).
- **Documentation**: `docs/LOGISTICS.md`, `docs/policies/DRIVER_TERMS.md`, driver sections within `docs/prd.md`, `docs/mvp.md`, `docs/database.md`, `docs/business-logic.md`.

### Can it safely remain dormant?

**Yes, at the database/backend level — cleanly separable.** `Order` has **no `driver_id` column**; delivery lives in a separate, optional 1:1 `DeliveryRequest` table joined via a unique FK. `DeliveryMethod` already has non-driver values (`PICKUP`, `FARMER_DELIVERY`/soon `SELLER_DELIVERY`). Making driver dormant at the backend is a service-layer/business-logic decision (stop creating `DeliveryRequest` rows, never reach `DRIVER_*` order statuses), not a schema change.

**Partially entangled, needs care:**
- `OrderStatus`, `NotificationType`, `CancellationReason`, `AnalyticsEventType` are **shared enums** with driver-lifecycle values interleaved among generic values (e.g. `DRIVER_SEARCHING`, `DRIVER_ASSIGNED` inside the same enum as `PENDING`/`CONFIRMED`). Dormant driver code means these values stay defined-but-unreachable — consistent with the codebase's own existing precedent for unused enum members — not a clean split.
- Wallet/ledger has `WalletOwnerType.DRIVER`/`RecipientType.DRIVER` members — additive, not structurally required; a driver-less order simply never produces a `DRIVER_EARNING` entry.
- Frontend: `types/order.ts` (shared between buyer and seller pages) bakes `DeliveryMethod`/`OrderStatus`/`CancellationReason` driver values into the same types buyer/seller checkout and order-detail pages consume — hiding driver UI requires touching these shared types and the buyer checkout/order-detail pages, not just deleting `app/driver/*`.
- Admin: driver/delivery tabs are embedded inside the shared `analytics/` and `reports/` pages, not isolated — hiding them means conditional rendering inside those files, not deleting whole files.

**Recommendation**: feature-flag/hide driver UI entry points (checkout delivery-method option, admin nav items, driver dashboard routes) rather than deleting code — this is a Phase 25 task, not this phase's.

---

## 7. Current Database Structure

~100 tables across 82 model files. Grouped:

| Group | Tables |
|---|---|
| Users/auth | users, refresh_tokens, email_tokens, user_devices |
| Role profiles | farmer_profiles, farms, farmer_documents, buyer_profiles, driver_profiles, vehicles, vehicle_documents, driver_locations, driver_cooldowns, driver_sessions, driver_location_history |
| Products/categories | product_categories, products, product_images, product_price_tiers, product_price_history, product_reviews, product_reports, product_stock_alerts, product_bulk_import_jobs, inventory_transactions, favorites, ratings, buyer_search_history |
| Cart | carts, cart_items |
| Orders | orders, order_items, order_status_history, order_groups, order_events, recurring_orders, rfqs, quotes, stock_reservations |
| Payments/wallet/ledger | payments, transactions, payment_attempts, payment_webhooks, financial_transactions, wallets, wallet_transactions, payouts, refunds, escrows, disputes, invoices, commission_rules, pricing_rules, surge_rules, financial_audit_logs, financial_daily_metrics |
| Notifications | notifications, notification_preferences, notification_templates, notification_type_preferences, announcements |
| Reviews/complaints | complaints |
| Addresses/locations | addresses, regions |
| Delivery/driver/logistics | delivery_requests, driver_offers, driver_assignments, driver_daily_metrics, gps_anomalies, dispatch_logs |
| Analytics/experiments/AI | analytics_events, analytics_alert_rules, analytics_alerts, daily_analytics, buyer_daily_metric, farmer_daily_metric, product_daily_metric, region_daily_metric, hourly_metrics, metrics_dictionary, experiments, experiment_variants, experiment_assignments, ai_query_logs, risk_scores, report_exports, scheduled_reports |
| Chat/messaging | conversations, conversation_participants, messages, message_attachments, message_reports, user_blocks |
| Admin/audit/risk | admin_actions, admin_roles, permissions, role_permissions, admin_users, admin_refresh_tokens, audit_logs, support_tickets, support_ticket_notes, data_requests |
| Feature flags/settings | platform_settings, feature_flags |
| Infra/system | outbox_events, background_jobs |

**Migration history**: 20 files, linear chain, **zero destructive operations** (`drop_table`/`drop_column`) in the entire history — every change so far has been additive. This is favorable: a future "make driver dormant" change can follow the same additive precedent.

**Product/Category schema detail** (the central table for the Optom.uz pivot): `products` has `farmer_id` (**NOT NULL** FK → `farmer_profiles`), `farm_id` (nullable), `category_id` (NOT NULL FK → `product_categories`), `name`, `slug`, `description`, `price`, `currency`, `unit` (enum), `available_quantity`, `minimum_order_quantity`, `harvest_date` (nullable), `expiry_date` (nullable), `quality_grade` (nullable enum), `origin_region` (free text), `sku`, `delivery_available`/`pickup_available`, `status`, `moderation_status`, denormalized rating/view counts, `search_vector`. **No JSONB/flexible-attributes column exists.** `product_categories` is already a proper self-referencing table (`parent_id`), not a fixed enum — this part is already general-marketplace-ready.

---

## 8. Proposed Optom.uz MVP Database Structure

No migration is being written in this phase — this is a proposal for Phase 23/24 to execute. Principles:

1. **Do not create per-industry tables.** Keep one `products` table for all categories; add a single **`attributes JSONB`** column for category-specific specs (screen size, fabric type, grade, packaging unit, etc.), validated at the application layer per category (e.g. a `category_attribute_schema` lookup, itself just a JSONB-described schema per category — no new table sprawl).
2. **Rename, don't restructure**, the seller side: `farmer_profiles` → conceptually `seller_profiles` (table rename via migration, FK columns renamed `farmer_id` → `seller_id`), `farms` becomes optional (`business_locations` or similar — a seller may have zero, one, or many physical locations, not mandatory).
3. **Loosen `products.farmer_id` NOT NULL** requirement's *meaning* (it becomes `seller_id`, still NOT NULL — every product needs a seller — just no longer implies "farm").
4. **Make `harvest_date`/`expiry_date`/`quality_grade`/`origin_region` fully optional and category-conditional** — either move them into the new `attributes` JSONB for produce-category listings, or leave as nullable top-level columns that simply go unused for non-agriculture categories (lower-risk option, no migration needed beyond documentation — my recommendation for Phase 24, since these are already nullable).
5. **Driver/logistics tables**: no schema change — leave all 13 tables in place, dormant (§6). This avoids any destructive migration and keeps re-activation cheap in ~1 year.
6. **Everything else** (orders, payments, wallet, notifications, chat, admin/RBAC, analytics) needs no structural DB change for MVP — only enum-value and naming updates where they say "farmer."

---

## 9. Current Roles

- **`UserRole`** (marketplace-facing): `FARMER`, `BUYER`, `DRIVER`, `ADMIN`. No generic `SELLER` role exists — sellers are hardcoded as `FARMER` throughout (~823 references across models/services/API combined, per grep).
- **`AdminRoleName`** (back-office RBAC, real `admin_roles`/`role_permissions` tables): `SUPER_ADMIN`, `ADMIN`, `MODERATOR`, `FINANCE_MANAGER`, `LOGISTICS_MANAGER`, `SUPPORT_MANAGER`.

| Current role | Purpose | Needed for MVP? | Merge/rename? | Notes |
|---|---|---|---|---|
| `FARMER` | Seller | Yes, renamed | Rename → `SELLER` | Costliest rename in the whole codebase — touches role enum (persisted DB values), ~8 model FKs, ~66 schema classes, 30 API route modules, frontend route tree, admin nav |
| `BUYER` | Buyer | Yes | Keep as-is | Already generic |
| `DRIVER` | Delivery partner | No, for MVP | Keep defined, unused | Don't remove the enum value — just stop onboarding/routing to it; needed again in ~1 year |
| `ADMIN` | Marketplace-facing admin flag (separate from AdminUser/RBAC) | Yes | Keep | |
| `SUPER_ADMIN`/`ADMIN`/`MODERATOR`/`FINANCE_MANAGER`/`SUPPORT_MANAGER` (admin sub-roles) | Back-office RBAC | Yes | Keep | Already generic, not agriculture-specific |
| `LOGISTICS_MANAGER` (admin sub-role) | Manages driver/dispatch ops | No, for MVP | Keep defined, unstaffed | Dormant along with the rest of logistics |

## 10. Proposed Roles

- **Marketplace-facing**: `SELLER`, `BUYER`, `ADMIN` for MVP. `DRIVER` stays defined in the enum (not deleted — persisted rows/migrations reference it) but unreachable via onboarding/API surface until the logistics phase.
- **Admin back-office**: unchanged 6-role RBAC (already generic enough); `LOGISTICS_MANAGER` simply goes unstaffed for now.

---

## 11. Current Product/Listing Architecture

Already covered in detail in §7. Summary against the requested checklist:

| Requirement | Supported today? |
|---|---|
| price | Yes (`Numeric(12,2)`, CHECK > 0) |
| quantity | Yes (`available_quantity`) |
| unit | Yes (enum: KG/TON/LITER/PIECE/BOX/BAG/CRATE — generic enough, minor ag lean on TON, harmless) |
| minimum order quantity | Yes (`minimum_order_quantity`, CHECK > 0) — **exactly matches the steel-pipe example in the phase brief** |
| location | Partial — via `origin_region` (free text) and the seller's address, not a per-listing structured location |
| seller | Yes, but hardcoded as `farmer_id` |
| category | Yes — real, flexible, self-referencing table already |
| images | Yes (`product_images`, ordered, cascade-deleted) |
| description | Yes |
| attributes | **No** — no JSONB/flexible column exists; category-specific specs have no home today |
| availability/status | Yes (`status`: DRAFT/ACTIVE/OUT_OF_STOCK/INACTIVE, plus separate `moderation_status`) |

**Conclusion**: the model is close — quantity/unit/MOQ/price/category/images/description/status all already work exactly as the phase brief's steel-pipe example requires. The two gaps are (1) no generic attributes field, and (2) the seller relationship is named/typed as "farmer" specifically. Both are addressed in §8/§12, to be executed in a later phase.

## 12. Proposed Universal Marketplace Architecture (Product Layer)

- Keep `products`/`product_categories`/`product_images`/`product_price_tiers` exactly as-is structurally.
- Add `products.attributes JSONB DEFAULT '{}'` for category-specific key/value specs (steel pipe: diameter/material/standard; textile: fabric/color/size; electronics: model/warranty — all without new tables).
- Rename `farmer_id` → `seller_id` (FK still NOT NULL — every listing needs an owner), rename `farmer_profiles` → `seller_profiles`.
- Leave `harvest_date`/`expiry_date`/`quality_grade`/`origin_region` as nullable columns (already nullable) — they naturally go unused for non-perishable categories, no schema change required, revisit only if they prove to be UI/UX clutter for non-agriculture sellers.
- No per-category tables, ever — this matches the phase brief's explicit instruction and is already the direction the existing `product_categories` design was heading.

---

## 13. Frontend Audit (`frontend/`)

**Route inventory**: `page.tsx` (home/splash), `login/`, `cart/`, `categories/[slug]/`, `products/` (list+search+filter), `products/[slug]/`, `messages/`, `notifications/`, `settings/`, `support/`, plus three full role trees: `buyer/*` (11 pages), `farmer/*` (12 pages), `driver/*` (9 pages).

**Buyer flow vs. target** (Home → Categories → Search → Product → Cart → Order → Profile): all 7 steps present in substance; gap is **no dedicated `/categories` index page** — category browsing is currently a filter dropdown inside `products/page.tsx`, not its own landing step. Extras beyond target: `favorites`, `analytics`, `refunds` — harmless, but worth an explicit include/cut decision.

**Seller flow vs. target** (Home → My Products → Add Product → Orders → Sales → Profile): all present except **no page literally named "Sales"** — revenue figures live inside `farmer/analytics`. Extra: `farmer/farms` (physical farm/field CRUD with hectares/lat-long) — an agriculture-only concept with no general-marketplace equivalent, would need to become optional "business location" or be dropped from the seller flow entirely for non-agriculture sellers.

**Driver footprint**: not confined to `app/driver/*` — `types/order.ts` (shared by buyer AND seller order pages) bakes driver-specific `OrderStatus`/`DeliveryMethod`/`CancellationReason` values into the same types those pages consume; `buyer/checkout` has delivery-method selection as a core (not optional) form field; `LiveMap`/`DeliveryChat` components are imported into both buyer and seller order-detail pages. **Not cleanly excisable by deleting a folder** — descoping driver UI touches shared order types and the checkout/order-detail pages.

**Branding**: ~13 literal "Agrosotib" strings (easy). Deeper problem: "Fermer"/"Farmer" is threaded through ~112 code-level references across 31 files (types, route paths, UI copy) — a real rename, not string replacement.

**Data layer**: no state-management library, hand-written fetch wrapper + typed interfaces per domain in `types/*.ts` (this is the de facto API contract layer, hand-maintained, no OpenAPI codegen) — appropriately minimal for the project's size, no over-engineering found.

## 14. Admin Panel Audit (`admin/`)

**26 pages** across Dashboard, Users, Farmers (="Sellers"), Drivers, Products, Categories, Orders, Deliveries, Payments, Refunds, Payouts, Analytics, Alerts, Reports, Support, Complaints, Announcements, System, Settings, Audit.

**Vs. target nav** (Dashboard, Users, Sellers, Products, Categories, Orders, Transactions, Complaints, Settings): every target item exists (Sellers only under the "Farmers" label; "Transactions" exists as "Payments" + separate "Refunds"/"Payouts"). **11 extra sections beyond target**: Drivers, Deliveries, Payouts, Analytics, Alerts, Reports, Announcements, System, Audit — of these, Drivers/Deliveries (and the driver tabs embedded inside Analytics/Reports) are the clear logistics-deferral candidates; the rest (Payouts, Alerts, Reports, Announcements, System, Audit) are legitimate advanced admin ops tooling, a scope/complexity call rather than a hard removal.

**Driver footprint**: `drivers/`, `drivers/[id]/performance/`, `deliveries/` pages; driver/logistics tabs inside `analytics/`; `driver_report`/`delivery_report` types inside `reports/`; a "Haydovchilar" (Drivers) group in the global search.

**Branding**: only ~5 literal "Agrosotib" touchpoints (login page, layout metadata, sidebar header, localStorage key names) — easy. "Farmer"/"Driver" are first-class TypeScript domain types (`AdminFarmerRead`, `DriverAdminStatus`) threaded through 21+ and 22+ files respectively — same deep-rename pattern as frontend.

## 15. API Audit

90 router files under `backend/app/api/v1/`, mounted via one aggregator (`router.py`). Grouped: Admin (28 files), Auth/account (4), Buyer (8), Farmer/Seller (6), Driver (5), Marketplace/product (8), Order/commerce (7), Communication (4), Payments/finance (5), Platform (3: ai, events, ws). No obviously unused API groups found — every router maps to a real frontend/admin consumer per the frontend/admin audits above, except the AI (`/ai`) and Experiments (`/admin/experiments`) groups, which exist but are not wired into any user-facing flow (consistent with §2's findings — architecture-only). Route prefixes containing role names (`/farmer`, `/farmers`, `/driver`) are the ones that would need versioned handling (new `/seller` prefix, deprecate `/farmer`) rather than a silent rename, to avoid breaking any external consumer.

---

## 16. Security / Code Quality Findings

- **Static checks, run fresh this phase**: `ruff check app` → clean. `black --check app` → clean. `python -m compileall app` → clean, zero errors. `npx tsc --noEmit` (frontend) → clean.
- **TODO/FIXME/XXX**: zero real occurrences (3 "XXX" hits are all false positives — a SKU placeholder string and a docstring showing phone-format syntax).
- **Hardcoded secrets**: no leaked real secrets found. Two **insecure-by-default config values** flagged: `JWT_SECRET_KEY` defaults to `"change-me"` and `PAYMENT_WEBHOOK_SECRET` defaults to `"change-me-webhook-secret"` in `app/core/config.py` — safe as long as env vars always override in any real deployment, but nothing currently *asserts* that at startup. Worth a startup guard in a hardening phase (not this one).
- **`arbitrary_types_allowed`**: zero occurrences — no Pydantic escape hatches.
- **`# noqa`**: 17 occurrences (spot-checked one, justified/documented). **`# type: ignore`**: 2 — low.
- **Live `.env` files exist alongside `.env.example` in the working tree** (backend/frontend/admin/infra) — flagged for confirmation that `.gitignore` actually excludes the non-`.example` files before any future commit sweep (not verified as leaked in this audit; just flagged as worth double-checking).
- **Production-readiness gap** (independent of rebranding): `frontend/Dockerfile` and `admin/Dockerfile` are dev-mode only — `npm run dev`, no multi-stage build, no `next build`/`next start`, no non-root user — unlike `backend/Dockerfile.prod`, which does this correctly. Not a security hole today (backend's prod image is fine), but frontend/admin have no production image path yet.
- **Overall code-quality impression**: unusually disciplined for a 20-phase build — every mock/stub integration is consistently documented at the point of use, no dead code clusters found, no duplicated subsystems, requirements.txt has zero unused packages (all 17 backend dependencies map to real usage).

## 17. Current Build/Run/Test Status

Verified fresh in this session (Desktop repo, `backend/.venv`):

- `python -m compileall app -q` → **0 errors**
- `ruff check app` → **clean**
- `black --check app` → **clean**
- `pytest tests -k pure` → **148 passed**, 0 failed (DB-independent logic suite)
- `npx tsc --noEmit` (frontend) → **clean**, 0 type errors

Not re-verified in this pass (already confirmed working earlier the same day, in a separate Docker-deployment debugging session at `C:\Agrosotib`, a mirror checkout used specifically for Docker testing): `docker compose up -d` brings up all 6 services (postgres healthy, redis, backend, frontend, admin, nginx all running), backend `/health` and `/ready` both return 200. That session also fixed one real bug (a self-inflicted file corruption in `notification_service.py` from a manual edit, unrelated to this audit) — already resolved and not reflected as an issue here.

**No new errors were introduced or discovered as blocking during this audit.** The project currently builds, compiles, lints, and passes its pure test suite cleanly.

---

## 18. Risks

1. **Naming rename cascades further than it looks.** `FARMER`/`farmer_id` touches persisted DB enum values, 20 migrations' worth of schema, ~66 Pydantic schema classes, 30 API route modules (URL-contract-breaking), and both the frontend and admin route trees + shared type files. This is the single largest risk in the whole repositioning — treat it as its own dedicated phase with a real migration strategy (additive columns/values first, deprecate old ones second — never a same-day rip-and-replace).
2. **Shared enums mean "dormant" driver code isn't fully isolated.** `OrderStatus`, `NotificationType`, `CancellationReason`, `AnalyticsEventType` interleave driver values with generic ones. A careless refactor that tries to "clean up" these enums could accidentally break the generic order lifecycle.
3. **Frontend `types/order.ts` is shared** between buyer and seller pages and already bakes in driver-specific status values — hiding driver UI requires touching this shared file, which both flows depend on; a mistake here breaks buyer AND seller order pages simultaneously.
4. **No production Dockerfile for frontend/admin.** Not a blocker for audit/dev, but would block a real production deploy regardless of branding — flag for Phase 26.
5. **Celery has never run live in this environment.** The background-job architecture is unverified in practice; before relying on it for real outbox/payment-timeout processing, it needs an actual live-run test, not just code review.
6. **`.env` files with real dev values exist in the working tree** — low risk (dev-only values, `.gitleaks.toml` and a CI gitleaks job already exist as a safety net) but worth a manual confirmation pass before any push.
7. **No monitoring/observability** — not this phase's problem, but a genuine gap that will make any future incident (during rename/migration work in particular) harder to detect quickly.

---

## 19. Recommended Phase 22 — Branding Pass (Surface-Level Only)

Rename "Agrosotib" → "Optom.uz" everywhere it is a **cosmetic string, not a schema/API/enum value**: README, all `docs/*.md` titles, UI headers/metadata (`layout.tsx` titles, login page copy), `package.json` `name` fields, mobile `pubspec.yaml` name/description, Docker image tag in CI, default DB name/S3 bucket name in config defaults, localStorage key prefixes, seed-script admin email domain. **Do not touch** `FARMER`/`DRIVER` enum values, route prefixes, or table names in this phase — those are Phase 23.

## 20. Recommended Phase 23 — Role/Domain Generalization (FARMER → SELLER)

A dedicated migration phase: add new `SELLER` enum value alongside `FARMER` (additive), dual-write/dual-read period if any live data exists, rename tables/columns (`farmer_profiles`→`seller_profiles`, `farmer_id`→`seller_id`) via proper Alembic migrations (never edit old migration files), add versioned `/seller/*` API routes alongside deprecated `/farmer/*` (redirect or dual-mount, then remove old prefix in a later cleanup), update frontend `app/farmer/`→`app/seller/` route tree and shared types, update admin "Farmers"→"Sellers" nav + types.

## 21. Recommended Phase 24 — Universal Product Schema

Add `products.attributes JSONB` column (additive migration), build a minimal category→attribute-schema mechanism (admin-configurable, JSONB-described, no new tables per category), decide the fate of `harvest_date`/`expiry_date`/`quality_grade`/`origin_region` (recommendation: leave nullable, hide from non-produce-category product forms at the UI layer rather than dropping columns), update product creation/edit forms in both frontend and any future seller-facing UI to render fields per-category.

## 22. Recommended Phase 25 — Driver/Logistics Dormancy

Feature-flag the driver/delivery entry points rather than deleting code: hide `AGROSOTIB_DRIVER`/driver delivery-method option from buyer checkout, hide Drivers/Deliveries admin nav items and the driver tabs inside Analytics/Reports, stop registering driver-specific Celery beat entries, keep all 13 driver/logistics tables and their migrations untouched and dormant, produce a short "how to re-activate" doc for the future logistics phase (~1 year out) so this isn't re-discovered from scratch.

## 23. Recommended Phase 26 — MVP Hardening & Launch Readiness

Real payment gateway integration (replace `MockPaymentProvider`), real SMS/OTP provider, real S3 storage backend if scale requires it, production Dockerfiles for frontend/admin (multi-stage, `next build`/`next start`, non-root user — mirroring `backend/Dockerfile.prod`), add basic monitoring/error-tracking (even a lightweight option), enforce non-default `JWT_SECRET_KEY`/`PAYMENT_WEBHOOK_SECRET` at startup, wire real CI deploy targets (currently placeholder), rewrite `docs/policies/*` for the buyer+seller-only MVP scope (retire `DRIVER_TERMS.md` to a future-phase draft, generalize `FARMER_TERMS.md`), full manual QA pass across buyer/seller/admin flows only.

---

### SAFE TO CHANGE NOW
- Cosmetic branding strings that don't touch DB schema, enum values, API URLs, or persisted data: README, docs titles, UI header/metadata text, `package.json` names, mobile app display name, Docker image tag names, config *default values* for names (e.g. default S3 bucket name string) — as long as no code path depends on the literal string matching something else.

### MUST NOT CHANGE YET
- `UserRole` enum values (`FARMER`, `DRIVER`) and any other enum with persisted or API-contract meaning.
- Table/column names (`farmer_profiles`, `farmer_id`, etc.) — needs a proper migration, not a rename.
- API route prefixes (`/farmer`, `/farmers`, `/driver`) — breaking change for any consumer.
- Existing Alembic migration files — never edit history, only add new additive migrations.
- `docker-compose.yml` service topology — works today, don't change without a tested reason.
- Existing passing tests — don't modify test expectations to make a broken change "pass."

### DEFER TO FUTURE
- Entire driver/logistics subsystem (models, services, APIs, frontend `app/driver/*`, admin Drivers/Deliveries pages, driver-specific Celery tasks) — keep dormant, not deleted, per §6/§22.
- Real external integrations: payment gateway, SMS provider, S3 storage, AI/LLM, monitoring.
- Mobile app build-out (currently unstarted — build it fresh with seller/buyer-only structure when the time comes, per the frontend/mobile agent's finding that there's nothing to untangle there).
- Full analytics/BI rollup engine, Experiments/A-B testing, Announcements, Alert-rule engine, Scheduled reports — advanced admin tooling beyond MVP necessity.

### POTENTIALLY DANGEROUS CHANGES
- Renaming `UserRole.FARMER` without an additive-migration strategy — cascades into persisted DB rows, 20 migrations' worth of schema history, and API contracts simultaneously if done carelessly.
- Editing `OrderStatus`/`NotificationType`/`CancellationReason`/`AnalyticsEventType` enums to "clean up" driver values — these are shared with the generic order/notification lifecycle; a mistake here breaks core commerce flows, not just driver features.
- Modifying `frontend/types/order.ts` or `frontend/app/buyer/checkout` to remove driver options without checking `frontend/app/farmer/orders/[id]/page.tsx`, since both consume the same shared types.
- Dropping any driver/logistics table or column — no destructive migration is needed or recommended; dormancy achieves the same product goal with zero data-loss risk.
- Changing `JWT_SECRET_KEY`/`PAYMENT_WEBHOOK_SECRET` handling in a way that could invalidate existing sessions in a live environment (not a concern pre-launch, but flag for whoever executes Phase 26).
