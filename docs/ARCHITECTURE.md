# Agrosotib — Architecture

Phase 20 spec §1, §200-201. A system-level map for someone new to the
codebase. Per-domain depth lives in docs/database.md (schema),
docs/business-logic.md (invariants), and docs/api.md (endpoints) — this
document is the picture those three assemble into.

## What Agrosotib is

A B2B agricultural marketplace for Uzbekistan connecting three seller/
buyer-side roles — **farmers** (sell produce), **buyers** (restaurants/
shops/supermarkets), **drivers** (deliver) — through one platform, with a
back office (**admin**) operating it and an **AI layer** as an optional,
non-load-bearing enhancement on top.

Per spec §201, the guiding principle for every phase of this build has
been: **transaction-first, logistics-first, reliability-first,
security-first — not AI-first.** Every AI-adjacent feature in this
codebase (Phase 19's forecasting/recommendations/fraud scoring/admin
assistant) is built on deterministic, rule-based logic that runs whether
or not a real ML/LLM model is ever plugged in (see docs/AI.md) — the
platform's core value (farmers reliably get paid, buyers reliably get
their orders, drivers reliably get matched and paid) never depends on AI
being available.

## Component map

```
                         ┌─────────────┐
                         │   Buyers    │
                         └──────┬──────┘
┌──────────┐   ┌──────────┐    │    ┌──────────┐   ┌──────────┐
│ Frontend │   │  Admin   │    │    │  Mobile  │   │  (Driver │
│ (Next.js)│   │ (Next.js)│    │    │(Flutter, │   │   app —  │
└────┬─────┘   └────┬─────┘    │    │ untouched│   │  mobile) │
     │              │          │    │ by these │   └────┬─────┘
     │              │          │    │  phases) │        │
     └──────┬───────┴──────────┴────┴──────────┴────────┘
            │  HTTP/JSON (Bearer JWT) + WebSocket
            ▼
     ┌─────────────────────────────────────────────┐
     │         nginx (reverse proxy, TLS)           │
     └──────────────────────┬────────────────────────┘
                             ▼
     ┌─────────────────────────────────────────────┐
     │        FastAPI backend  (this repo)          │
     │  api/  →  services/  →  repositories/  →  models/  │
     └───┬──────────┬──────────┬──────────┬─────────┘
         │          │          │          │
         ▼          ▼          ▼          ▼
   ┌─────────┐ ┌─────────┐ ┌────────┐ ┌──────────┐
   │Postgres │ │  Redis  │ │ Celery │ │ Storage  │
   │+PostGIS │ │(cache/  │ │(jobs/  │ │(local or │
   │         │ │rate-lim │ │ beat)  │ │  S3)     │
   │         │ │ /OTP/WS)│ │        │ │          │
   └─────────┘ └─────────┘ └────────┘ └──────────┘
```

## Layering (enforced, not just convention)

`api/` (FastAPI routers, request/response schemas) → `services/`
(business logic, transaction boundaries) → `repositories/` (SQLAlchemy
queries, no business logic) → `models/` (ORM, one file per domain
concept) — established in Phase 2 and held for every phase since. A
router never constructs a `select()` directly; a repository never raises
an `AppError`; a service never touches `Request`/`Response` objects. This
is what keeps 20 phases of one backend navigable rather than a ball of
mud — every file's job is unambiguous from which directory it's in.

## Domains, by phase

| Domain | Phases | Docs |
|---|---|---|
| Auth (phone+OTP, JWT) | 3 | database.md §3, business-logic.md |
| Farmer/Buyer/Driver profiles | 4, 5, 8 | database.md §4-5,8 |
| Products, cart, marketplace, search | 6, 12, 17 | database.md §6,15,20 |
| Orders, checkout, delivery lifecycle | 7, 8, 12, 13 | database.md §7-8,15-16 |
| Realtime (WebSocket, event/outbox) | 9 | database.md §12 |
| Payment, wallet, ledger, refund, payout | 10, 18 | database.md §13,21 |
| Admin panel, RBAC, audit, settings | 11, 19 | database.md §14,22 |
| Smart dispatch, dynamic pricing | 16 | database.md §19 |
| Communication (chat/support) | 14 | database.md §17 |
| Analytics & BI | 15, 19 | database.md §18,22 |
| Escrow, disputes, commission rules | 18 | database.md §21 |
| Fraud/risk scoring, AI layer, MFA, GDPR | 19 | database.md §22, docs/AI.md |
| Production hardening, security, deployment | 20 (this phase) | docs/SECURITY.md, docs/DEPLOYMENT.md |

## Data flow: the core transaction (spec §167)

```
FARMER registers → verified → lists PRODUCT → sets STOCK
                                                    │
BUYER registers → SEARCHes marketplace → places ORDER
                                                    │
                                              PAYMENT (mock provider)
                                                    │
                                          webhook confirms → ledger posts
                                          (buyer payment / platform
                                           commission / farmer earning
                                           legs, Phase 10)
                                                    │
                                          ESCROW created, HELD (Phase 18)
                                                    │
                                    farmer ACCEPTS → DRIVER assigned
                                    (dispatch: distance/capacity/rating/
                                     availability/acceptance-rate ranked,
                                     Phase 8/16)
                                                    │
                                    PICKUP → IN_TRANSIT → DELIVERED
                                                    │
                                              order COMPLETED
                                                    │
                                    ESCROW released (instant by default,
                                    or after a configurable hold delay)
                                                    │
                        ┌───────────────────────────┴──────────────────────┐
                        ▼                                                  ▼
              FARMER payout (wallet:              DRIVER payout (wallet, unchanged
              pending→available, gated             pre-Phase-18 release-on-completion
              by escrow)                           behavior — driver pay was never
                                                     escrowed, a deliberate scope cut)
                                                    │
                                          PLATFORM commission (credited
                                          to platform wallet immediately
                                          at payment time, not gated by
                                          escrow at all)
                                                    │
                                    buyer leaves REVIEW → feeds ANALYTICS
                                    (GMV/revenue/leaderboards/funnel/
                                     retention, Phases 15/19)
```

Every arrow in this diagram is real, shipped code — not aspirational.
The one deliberate architectural asymmetry (driver pay isn't escrowed,
only the farmer's leg is) is documented in `app/models/escrow.py`'s own
docstring and docs/database.md §21, not an oversight.

## Why these specific technology choices

- **FastAPI + SQLAlchemy 2.0 + Alembic**: async-capable where needed
  (WebSocket, webhook handling) while the ORM/migration story stays
  synchronous and battle-tested; Pydantic schemas give free request
  validation + OpenAPI docs from the same model.
- **PostgreSQL + PostGIS**: one database for both relational integrity
  (financial ledger, order state machine) and geospatial queries
  (expanding-radius driver matching) — no second specialized datastore
  needed for location.
- **Redis**: one instance, many uses (rate limiting, OTP storage, short-
  TTL caches, WebSocket connection bookkeeping) — deliberately not
  split into separate Redis instances per concern; this system's scale
  doesn't yet justify that operational complexity.
- **Celery**: background jobs (analytics rollups, reconciliation,
  reminders, cleanup) — chosen over a lighter-weight queue because it
  already had first-class Redis-as-broker support and this project
  needed scheduled (beat) jobs from Phase 8 onward, not just fire-and-
  forget tasks.
- **Next.js** (frontend + a *separate* admin app): two independent
  Next.js processes rather than one app with route-based role-gating —
  keeps the buyer/farmer-facing bundle free of admin-only code, and lets
  the admin app iterate/deploy independently.
- **Decimal, never float, for money**: established Phase 7, held for
  every financial feature since (Phase 10's ledger, Phase 16's dynamic
  pricing, Phase 18's escrow, Phase 19's fraud-scoring thresholds) — one
  shared `ROUND_HALF_UP` convention everywhere a monetary figure is
  computed.

## What's deliberately not built

Documented once here rather than repeated per-doc: no real payment
provider (Click/Payme) integration — `MockPaymentProvider` only, by
explicit spec instruction across every relevant phase; no real LLM/AI
provider — every AI-adjacent feature is a genuine, working rule-based
implementation, not a stub (see docs/AI.md); no admin/farmer/buyer
frontend for Phase 16-19's newer backend surfaces (dispatch/pricing,
buyers admin, disputes, risk/AI/MFA/data-requests/experiments) — backend-
complete, frontend intentionally deferred, consistent across four
consecutive phases; no real map/geocoding provider — haversine-based
`SimpleRoutingProvider` only.
