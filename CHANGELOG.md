# Changelog

All notable changes to Optom.uz (formerly Agrosotib), phase by phase. Format loosely follows
[Keep a Changelog](https://keepachangelog.com/); versioning follows
[Semantic Versioning](https://semver.org/) (spec §131).

## [1.0.0] — Phase 20: Production, Security, Deployment, QA & Launch

### Added
- Git repository initialized (previously none existed); `main`/`develop`
  branch strategy documented; `.github/workflows/ci.yml` (lint → unit
  tests → integration tests → security scan → build → deploy staging →
  smoke test → production approval → deploy production).
- `GET /ready` (readiness — DB + Redis connectivity), distinct from the
  existing `GET /health` (liveness).
- Catch-all `Exception` handler — every unhandled error now returns the
  standard `{"success": false, "error": {"code": "INTERNAL_ERROR", ...}}`
  envelope instead of a default framework response.
- `Strict-Transport-Security` and `Content-Security-Policy` headers
  (`SecurityHeadersMiddleware`), HSTS gated to `environment=="production"`.
- Production boot guard — refuses to start with default
  `jwt_secret_key`/`payment_webhook_secret` when `ENVIRONMENT=production`.
- Rate limiting on search (`/products/search*`, `/marketplace/search*`)
  and payment webhooks (IP-keyed, defense-in-depth alongside signature
  verification).
- Common-password blocklist + minimum-length check for admin password
  creation/reset (`validate_password_strength`).
- `backend/Dockerfile.prod` — multi-stage, non-root, production-only
  dependencies; `backend/Dockerfile` (dev) now also runs as non-root.
- `infra/nginx/nginx.prod.conf` — HTTPS with HTTP→HTTPS redirect, TLS
  1.2+, HSTS at the edge (local dev's `nginx.conf` untouched).
- `.gitleaks.toml` secret-scanning config.
- `docs/ARCHITECTURE.md`, `docs/DEPLOYMENT.md`, `docs/SECURITY.md`,
  `docs/PAYMENTS.md`, `docs/LOGISTICS.md`, `docs/AI.md`, `docs/ADMIN.md`,
  `docs/RUNBOOK.md`, this changelog, and
  `docs/policies/{PRIVACY_POLICY,TERMS_OF_SERVICE,FARMER_TERMS,
  DRIVER_TERMS,REFUND_POLICY,FAQ}.md`.

### Audited (no code change — confirmed already correct)
- SQL injection surface: 100% parameterized queries, zero raw
  string-interpolated SQL against request-supplied values.
- IDOR pattern: every owned-resource lookup goes through an
  owner-scoped repository method.
- Idempotency/consistency: payment idempotency keys, webhook dedup,
  wallet row-locking, refund/payout state-machine guards, stock
  `SELECT ... FOR UPDATE` — all present since the phase each shipped.
- Rate-limit coverage: OTP, admin login, payment, refund, payout, AI
  already covered; search and webhook were the two genuine gaps, closed
  this phase.

### Explicitly not done in this phase (see docs/DEPLOYMENT.md)
Live load/stress/penetration testing, production database/Redis/storage/
email/SMS/domain provisioning, backup/restore drill, JSON log formatting,
APM/error-tracking integration, connection-pool tuning against real load
— all require live infrastructure this sandbox does not have. See
docs/DEPLOYMENT.md's launch checklist for the exact status of each.

## Phase 19 — Admin Panel, Analytics, AI & Platform Intelligence
Fraud/risk scoring, AI layer (forecast/price-recommendation/
recommendations/admin-assistant, all rule-based fallback — see
docs/AI.md), admin TOTP MFA, GDPR data export/deletion requests, A/B
testing architecture, admin escrow + commission-rule CRUD (closing a
Phase 18 gap), required-reason enforcement on product moderation and
driver reassignment, buyer business verification, farmer-document
approve/reject, DAU/WAU/MAU, product-level conversion funnel, abandoned-
cart/checkout tracking, zero-result search tracking, three new alert
metrics.

## Phase 18 — Payment, Wallet, Escrow & Financial System
Escrow (hold-then-release on the farmer's earning, instant-release by
default), buyer disputes (freeze escrow, admin-resolved via the existing
refund flow), optional per-seller-type/category commission rules,
`Payment.commission_rate_snapshot` frozen and read back everywhere it
matters, `Payout` retry + `/withdrawals`, buyer wallets, two new
scheduled jobs, finance-dashboard escrow/commission/net-revenue fields.

## Phase 17 — Marketplace, Product Discovery & B2B Ordering Engine
Wholesale quantity-based pricing tiers, product quality/origin/expiry/
SKU (Cyrillic-aware), category tree, Cyrillic/Latin search
normalization, product reports, price/inventory history, full RFQ →
Quote → Accept → Order negotiation, recurring-order architecture,
per-order invoice + PDF, farmer CSV bulk import, Redis caching.

## Phase 16 — Smart Dispatch & Dynamic Pricing Engine
`OFFER_SENT` delivery state, optional `PricingRule`/`SurgeRule` dynamic
pricing with price-freeze on first driver acceptance, driver surge-share
split, no-driver price escalation, dispatch audit log, GPS anomaly
detection, driver-cancellation cooldown, driver quality score, routing
cache, optional proof-of-delivery, admin dispatch/pricing panels.

## Phase 15 — Analytics, BI & Business Intelligence
Raw `analytics_events` stream, GMV/revenue/AOV/cancellation/region/
driver-leaderboard/category/demand-supply/dispatch/distribution/peak-
hours/monthly-cohort analytics, driver online-session tracking, daily
financial reconciliation + CRITICAL-alert-on-mismatch, region resolution,
analytics alert rules, scheduled reports, PDF + streamed CSV/XLSX export,
self-service analytics pages for driver/farmer/buyer.

## Phase 14 — Communication, Chat, Notifications & Support
Unified `conversations`/`messages` (replacing separate delivery-chat and
support-ticket-message tables), attachments, edit/delete/report/block,
presence/typing, support tickets on the same chat system with SLA +
escalation, notification type overrides + templates, admin announcements,
session management, phone/email change flows, new-device security
alerts.

## Phase 13 — Driver Marketplace & Smart Dispatch Engine
Expanding-radius driver matching + ranking score, race-safe driver
offers (accept/reject, 30s expiration, idempotency, rate limit), full
delivery lifecycle with pickup code, driver cancellation/reassignment,
visible-before-accept driver earnings, buyer live tracking with map
embed, complaints.

## Phase 12 — Marketplace, Search, Cart & Checkout Engine
Stock reservation (hold → sold/released), product reviews, stock alerts,
search history + ranking + autocomplete, pickup codes, one-click
group-order payment.

## Phase 11 — Admin Panel, RBAC & Platform Management
Full RBAC (6 roles, permission table), admin email+password auth,
generic user/order management, category CRUD, product moderation, driver
suspend/reassignment, financial reports + CSV/XLSX/PDF export, audit log,
platform settings + feature flags + maintenance mode, system monitoring,
admin Next.js frontend.

## Phase 10 — Payment, Wallet & Financial Ledger
Double-entry ledger, farmer/driver/platform wallets (pending → available
lifecycle), refunds, payouts, webhook signature + idempotency,
reconciliation, admin finance dashboard — `MockPaymentProvider` only.

## Phase 9 — Realtime Tracking & Notification Engine
Event system + outbox pattern, generic authenticated `/api/v1/ws`,
notification center, push device registry, SLA monitoring + reminders,
admin realtime dashboard + dead-letter events.

## Phase 8 — Driver & Logistics Engine
Driver profile/vehicle/documents/location, expanding-radius matching,
delivery lifecycle, driver payout, buyer live tracking, background jobs,
admin driver/delivery monitoring.

## Phase 7 — Orders & Checkout
Cart → OrderGroup → per-farmer Order checkout, order state machine, stock
concurrency handling, mock payments, commission, delivery-fee formula,
farmer accept/reject.

## Phase 6 — Products & Cart
Product CRUD + images, categories, full-text/filter/radius search, cart.

## Phase 5 — Buyer Module
Buyer profile, addresses, farmer/product favoriting, admin suspend.

## Phase 4 — Farmer Module
Farmer profile, multi-farm CRUD + PostGIS, admin verification/suspend,
dashboard statistics, public profile.

## Phase 3 — Authentication & Authorization
Phone + OTP, JWT access/refresh with rotation, role selection, RBAC
scaffolding, Redis rate limiting, security middleware.

## Phase 2 — Database
Initial SQLAlchemy schema (27 tables), Alembic, PostGIS, Pydantic
schemas, repository layer.

## Phase 1 — Project Setup
Monorepo skeleton (backend/frontend/mobile/admin/infra), Docker Compose,
`.env.example`, linting/formatting configuration.
