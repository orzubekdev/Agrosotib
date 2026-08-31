# Agrosotib — Payments, Wallet & Escrow

A topic-level guide. Full schema: docs/database.md §13, §21. Full
invariants: docs/business-logic.md §13, §21. Full endpoint list:
docs/api.md §14, §22.

## The three-legged split

Every paid order splits into exactly three ledger legs at payment time
(`PaymentService._post_to_ledger`):

1. **Buyer payment** — debited from the buyer, credited to the platform
   account.
2. **Platform commission** — two sub-legs (`product` commission, deducted
   from the farmer's cut; `buyer_service_fee`, added on top of what the
   buyer pays) — both land in the platform's available wallet balance
   *immediately*, never gated by escrow.
3. **Farmer earning** — subtotal minus commission, credited to the
   farmer's **pending** wallet balance (not available yet).

Driver pay is a *separate* leg, recognized at delivery completion
(`delivery_service.py`), unrelated to the payment-time split above.

## Escrow (Phase 18)

The farmer's pending → available move is gated by an `Escrow` row created
the instant payment succeeds. `escrow_release_delay_hours` (default `0`)
controls whether that gate is a no-op (instant release on order
completion, identical to pre-Phase-18 behavior) or a real hold window. A
buyer dispute can freeze an escrow mid-flight (`DISPUTED` status);
resolving the dispute either releases it or routes the money back through
the normal refund flow.

**Deliberately not escrowed**: driver delivery-fee earnings. Documented
scope cut, not an oversight — see `app/models/escrow.py`.

## Commission

Flat `platform_commission_rate` setting, optionally overridden by a
`CommissionRule` (seller_type + category, Phase 18, admin CRUD added
Phase 19) — the rate actually applied is frozen onto
`Payment.commission_rate_snapshot` at payment time and **read back** by
every later calculation (order completion, cancellation reversal, escrow
release, refund clawback) rather than recomputed from whatever the flat
rate happens to be *then*. This is the single most important invariant
in the financial system: a rate change mid-flight must never make the
ledger's commission entry disagree with the farmer's actual payout for
that order.

## Refunds

Buyer-requested (or auto-created on cancellation), admin-approved,
processed against the payment provider, full or partial. A refund
against an order with an active escrow marks that escrow `REFUNDED`/
`PARTIALLY_REFUNDED` as a side effect (`RefundService._process`) — one
refund code path serves both the buyer's own refund request and a
dispute resolved in the buyer's favor.

## Payouts / withdrawals

Farmer/driver-initiated, admin-processed (`PayoutService`). The
`Payout` model is the spec's "Withdrawal" concept, kept under its
original name (blast-radius reasons); `/api/v1/withdrawals` (Phase 18)
is a thin, spec-name-matching wrapper over the same service. Retry
(Phase 19) re-debits and re-attempts a FAILED payout up to
`payout_max_retries`.

## Reconciliation

Daily job (`jobs.financial_reconciliation`, Phase 15) diffs order-derived
vs. ledger-derived GMV; a mismatch beyond `reconciliation_tolerance_uzs`
fires a CRITICAL alert. `POST /admin/finance/reconcile/order/{id}` checks
one order's debit==credit balance on demand (spec §112).

## Idempotency & consistency (see docs/SECURITY.md §8 for the full list)

Payment idempotency-key, webhook `(provider, event_id)` dedup, wallet
row-locking on every credit/debit, refund/payout state-machine guards
against double-processing. All reviewed and confirmed present as of
Phase 20 — none re-executed under real concurrent load in this sandbox.

## What's not real yet

`MockPaymentProvider` is the only payment provider wired up — no real
money moves anywhere in this system today. Integrating a real provider
(Click/Payme or similar) means implementing that provider's own
`PaymentProvider` interface (`app/services/payment_provider.py`) and its
webhook signature scheme — the rest of the payment/wallet/escrow/ledger
machinery needs no change to accept it.
