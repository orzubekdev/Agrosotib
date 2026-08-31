# Agrosotib — Logistics & Dispatch

A topic-level guide. Full schema: docs/database.md §7-8, §16, §19. Full
invariants: docs/business-logic.md §16, §19. Full endpoint list:
docs/api.md §9, §17, §20.

## The delivery lifecycle (spec §169)

```
ORDER CREATED (farmer accepted, ready for pickup)
        │
Find suitable drivers — expanding-radius search (5→30km),
ranked by distance / vehicle capacity / rating / availability /
acceptance rate (DriverMatchingService, spec §105)
        │
Driver receives an offer ("Yangi topshiriq bor") — 30s expiration,
race-safe accept (Idempotency-Key), per-minute rate-limited
        │
   ┌────┴────┐
 ACCEPT    REJECT (or expires)
   │           │
   │      next suitable driver gets an offer (spec §104)
   │      (repeats until accepted, or search exhausts and the
   │       buyer can retry/cancel — spec §67-68)
   ▼
Pickup → IN_TRANSIT → DELIVERED → COMPLETED
(each transition validated: only the assigned driver can move
this delivery's state — spec §121)
```

## Manual admin controls (spec §26, §106)

Admin can force-reassign a delivery to a specific driver
(`DeliveryService.admin_reassign`, spec §24) — required reason as of
Phase 20 (previously accepted but unenforced). A literal buyer/farmer
"pick your own driver from a list" (spec §106) is **not built** — the
matching algorithm is the only assignment path; a manual-pick UI would be
a real, separate feature on top of the existing candidate-driver-list
endpoint (`GET /admin/deliveries/{id}/candidates`), not yet exposed to
non-admin roles.

## Pricing (spec §170)

`DeliveryFeeService` computes distance + weight + vehicle-type + urgency,
extended in Phase 16 with an optional `PricingRule`/`SurgeRule` layer
(peak/night surcharge, demand/supply surge, floor/ceiling) — falls back
to a flat formula when no rule matches, same "optional override on a flat
default" shape used throughout this codebase's rule-based features. The
price is frozen (`pricing_version`) the moment a driver first accepts, so
a surge spike mid-delivery never retroactively changes what either side
owes.

## Capacity & routing (spec §171-173)

`VehicleType`-based capacity tiers reject an offer whose cargo exceeds
what the vehicle can carry (`vehicle_weight_tier_thresholds`). Routing is
`SimpleRoutingProvider` — haversine great-circle distance, no external
map API, wrapped in `CachedRoutingProvider` for Redis-cached repeated
lookups. Multi-stop delivery (spec §173) is **architecture-ready but not
built** — every delivery in this system is single pickup → single
dropoff; a multi-stop feature would need a new `DeliveryStop` table and
real route-ordering logic, not a small addition.

## Delivery proof (spec §174)

Configurable per delivery: OTP code shown to the recipient, or a photo/
signature upload (validated via the shared `image_validation.py` magic-
byte check — see docs/SECURITY.md §5).

## GPS & anomaly detection

Driver location updates are rate-limited per driver
(`LocationService`), broadcast over the generic `/ws/driver` WebSocket
channel to whoever's tracking that delivery. `GpsAnomalyService` (Phase
16) flags impossible-speed jumps, location teleports, and fake-stationary
patterns — informational/fraud-signal only, never blocks a delivery
automatically.

## Cancellation (spec §107)

Four distinct cancellation paths, each with its own eligibility rule and
side effects: buyer cancel (before farmer acceptance, or via the
no-driver-found retry/cancel flow), farmer cancel (before pickup),
driver cancel (reassigns rather than cancelling the order — spec §104's
reject flow, plus a cooldown penalty for repeated driver cancellations),
system cancel (search permanently exhausted with no admin/buyer action).

## What's not load-tested

Concurrent GPS updates from many drivers simultaneously (spec §95-96),
thousands of queued dispatch jobs (spec §97), and the driver-offer
race-safety under real concurrent accept attempts (spec §118) are all
structurally handled (row locks, idempotency keys, Redis-backed rate
limiting) but never exercised under real load in this sandbox — see
docs/DEPLOYMENT.md §9.
