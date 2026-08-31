# Agrosotib — AI Layer

Phase 20 spec §168, §201. Full technical detail: docs/database.md §22.
Full invariants: docs/business-logic.md §22 (invariant #106). This
document exists specifically to answer the question spec §201 poses:
**is Agrosotib an AI product?** No — see below.

## The one thing to understand about this layer

There is no real LLM or ML model integration anywhere in this codebase.
No API key, no AI client dependency, confirmed absent by direct grep at
Phase 19's build time. This is not a corner cut for time — it's the
literal deliverable spec §59/§135 asked for: **"AI unavailable → simple
moving average," "AI failure → rule-based system, never crash."** Every
AI-adjacent feature described below is built entirely on deterministic
logic that runs identically whether or not a real model is ever plugged
in. `app/services/ai_provider.py`'s `AIProvider` interface exists as the
seam a future real integration would implement — today it has exactly
one implementation, `RuleBasedFallbackProvider`, and that implementation
*is* the product, not a placeholder.

## What each AI-named feature actually does

| Feature | Real implementation | Spec §§ |
|---|---|---|
| Demand/GMV forecasting | Trailing-14-day moving average, extended flat across the horizon, with a simple confidence penalty (narrower for longer horizons / thinner samples) | 56-59 |
| Price recommendation | Blends a product's own price with its category's recent average selling price, adjusted by a stock-days-remaining-vs-demand ratio | 60-61 |
| Product recommendations | Buyer's own purchase-category history, ranked by rating; falls back to the platform-wide popular list for a buyer with no history | 62-64 |
| Farmer recommendations | Rating + completed-order-volume ranking (price-competitiveness and buyer-distance ranking are explicitly not implemented — see docs/database.md §22.3) | 65 |
| Driver ranking | Pre-existing dispatch matching (`DriverMatchingService`, Phase 8/16) — not a new AI feature, just reused for this purpose | 66 |
| Admin assistant | Pattern-matches a small set of known question shapes ("Bugun GMV qancha?", "Eng ko'p sotilgan product qaysi?", a region-decline question) to existing analytics queries; anything unmatched gets an honest "I don't understand yet," never an invented answer | 94-99 |
| Fraud/risk scoring | Rule-based point system (failed-payment bursts, shared-device accounts, unusual refunds, etc.) — spec §72 itself specifies "MVP: rule-based" | 67-77 |
| Content/image moderation | **Not built** — spec §78-79's optional AI moderation layer has no implementation; product/review moderation is entirely human-admin-driven today (`ProductModerationStatus`, `ProductReport`) | 78-79 |

## Why this design, not a "real" one

1. **No infrastructure to build on.** Wiring a real LLM provider means an
   API key, a billing account, and a cost-control story (spec §98-100) —
   none of which exist in this project or this sandbox, and none of
   which should be silently assumed on the user's behalf.
2. **The fallback has to be real anyway.** Spec §59/§135 mandate a
   working fallback regardless of whether a real model exists — so
   building the fallback first, as the only implementation, means there
   is nothing "fake" to eventually replace; the platform's core value
   never depended on AI in the first place.
3. **Hallucination protection is structural, not prompted-around**
   (spec §131). The admin assistant never generates text describing a
   number — every matched question is a direct database lookup. There is
   no generative step that could invent a statistic, because there is no
   generation at all.

## Safety rails already in place, ready for a real provider

- **Read-only** (spec §95): the admin assistant's every code path is a
  query, never a mutation — a future real LLM integration must preserve
  this, likely via a genuinely read-only database role/connection for
  whatever executes model-suggested queries (spec §97's "no DROP/DELETE/
  UPDATE/INSERT").
- **Rate limiting** (spec §98): every `/ai/*` endpoint is capped per
  caller per minute (`ai_rate_limit_per_minute`).
- **Cost tracking** (spec §99-100): `AIQueryLog` records category/query/
  response/latency/model/cost per call, masking phone/email patterns
  before persisting — `cost` is always `0` today (the fallback has no
  per-call cost), but the column exists so a real provider's per-token
  cost has somewhere to land without a schema change. Daily/per-user/
  admin cost limits (spec §100) are **not implemented** — there's
  nothing to limit yet at zero marginal cost; add them alongside the
  first real provider integration, not before.
- **Confidence surfaced, not hidden** (spec §132): every forecast
  response includes a `confidence` field; the admin assistant's fallback
  answer is visibly a "didn't understand" message, never a low-confidence
  guess presented as fact.
- **Model versioning** (spec §133): `model_name`/`model_version` are
  literal string constants (`"moving_average"`/`"v1"`,
  `"rule_based_price_intelligence"`, `"rule_based_lookup"`) on every
  response — there's no training run to version yet, so a database-
  backed model registry would be premature; the fields exist so a real
  model's actual version has somewhere to report itself later.

## Model monitoring (spec §134) — not applicable yet

Accuracy/latency/failure/drift tracking (spec §134) requires a model
making predictions against ground truth to measure drift against — a
moving average has no "drift" in the ML sense (it *is* the current data,
recomputed each call), so this doesn't apply to the current
implementation. It becomes a real requirement the day an actual trained
model replaces the moving average.

## If a real AI provider is added later

Implement `AIProvider` (one method: `answer(prompt) -> AIAnswer`) with
the real client, and swap `get_ai_provider()`'s return value —
`AIAssistantService`, `ForecastService`, `PriceIntelligenceService`, and
`RecommendationService` all call through this same seam, so no caller
needs to change. Add real per-user/daily cost limits (§100) and a model-
version/drift-tracking table (§133-134) at that point, not before — they
have no target to measure against until then.
