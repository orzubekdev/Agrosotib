# Agrosotib — Security

Phase 20 spec §1-99, §117, §141-149, §165. This is the security posture as
of Phase 20, written for whoever operates or audits this system next.
Where a control is **verified** it was exercised in this sandbox (unit
test, static check, or direct inspection); where it's **implemented, not
load/pen-tested** it is real code with no live infrastructure in this
sandbox to exercise it against (no Postgres/Redis/staging/internet-facing
instance — see every prior phase's honesty notes, restated once more here
because this phase is the one where it matters most).

## 1. Authentication

- **Marketplace users** (buyer/farmer/driver): phone + OTP only, **no
  password exists for this identity at all** — the strongest possible
  answer to "password policy" for that population is that there's nothing
  to brute-force. OTP is Redis-backed, SHA-256-hashed at rest
  (`app/services/otp_service.py`), rate-limited per-phone (per-minute
  *and* per-hour) and per-IP, and lockout-protected after
  `otp_max_attempts` wrong guesses (`otp_lockout_seconds`).
- **Admin accounts**: email + bcrypt-hashed password
  (`app/core/passwords.py`), separate JWT token family
  (`TokenType.ADMIN_ACCESS`/`ADMIN_REFRESH`), brute-force lockout
  (`failed_login_attempts`/`locked_until`), and optional TOTP MFA (Phase
  19 — RFC 6238, hand-rolled, no `pyotp` dependency, verified against the
  RFC's own Appendix B test vector in `tests/test_phase19_pure.py`).
  Password policy (Phase 20): minimum 8 characters, rejected against a
  ~24-entry common-password blocklist (`validate_password_strength()`),
  checked at admin creation and password reset — never at login, so an
  admin whose password predates this check can still sign in.
- **JWT**: 15-minute access tokens, 30-day refresh tokens with rotation
  (a used refresh token is immediately revoked and a new one issued —
  `app/services/token_service.py`); logout revokes the specific refresh
  token, logout-all revokes every session for that account. Admin tokens
  use a separate, shorter-lived pair (30 min access / 7 day refresh).

## 2. Authorization

- **RBAC**: 6 fixed admin roles (`AdminRoleName`), 50+ granular
  permission codes (`app/core/permissions.py`), enforced per-endpoint via
  `require_permission("resource.action")`. A legacy `User(role=ADMIN)`
  login (pre-Phase-11 backward-compat path) is granted every permission
  implicitly — documented, not a bypass, since that path requires the
  same underlying `users.role == ADMIN` gate.
- **IDOR**: every buyer/farmer/driver-scoped read or mutation resolves the
  resource through an owned-by-this-caller repository method (e.g.
  `get_owned_buyer_order`, `get_owned`) rather than a bare `get(id)` —
  established from Phase 5 onward and reconfirmed at every subsequent
  phase's IDOR-adjacent feature (RFQ accept, dispute detail, data-request
  list, etc.). **Not** re-audited end-to-end as a dedicated pass in this
  phase — this is a review of the pattern's consistent presence across
  ~250 endpoints' worth of code written over 20 phases, not a fresh
  per-endpoint IDOR test suite (that's the genuinely unverified item —
  see §Testing below).

## 3. Injection & input handling

- **SQL injection**: 100% SQLAlchemy Core/ORM `select()`/parameterized
  queries across the entire codebase — grepped for raw string-
  interpolated `SELECT`/`execute(f"...")` patterns; zero found outside
  test fixtures. Alembic migrations use `op.execute()` with f-strings in
  a handful of places (enum-rebuild/permission-seed DDL) — those
  interpolate fixed, code-defined enum/permission literals, never
  request-supplied values.
- **XSS**: this backend is a JSON API — it never renders HTML from
  user-supplied content (product descriptions, reviews, chat messages)
  server-side, so there's no server-side template-injection surface.
  Escaping user content at render time is the *frontend's* responsibility
  (React's default JSX escaping covers this for the existing Next.js
  apps) — flagged as the frontend team's explicit responsibility, not
  verified here (no frontend test suite exists yet, see docs/DEPLOYMENT.md).
  The one place this backend serves back arbitrary uploaded bytes
  (`/media`, product images) is restricted to a JPEG/PNG/WEBP allowlist
  with magic-byte sniffing (`app/services/image_validation.py`) — an
  uploaded file can never be HTML/SVG/JS that would execute if opened.
- **CSRF**: not applicable in the traditional sense — every mutating
  endpoint requires a `Bearer` JWT in the `Authorization` header, which a
  browser never attaches cross-site automatically (unlike a cookie).
  There is no cookie-based session auth anywhere in this system for CSRF
  to exploit. If a future change introduces cookie-based auth for any
  surface, CSRF tokens become a real requirement at that point — not
  before.

## 4. Rate limiting (spec §50-52)

| Surface | Limit | Location |
|---|---|---|
| OTP send | per-phone/min + /hour, per-IP/min | `otp_service.py` |
| OTP verify | lockout after N wrong attempts | `otp_service.py` |
| Admin login | per IP+email/min + account lockout | `admin_auth_service.py` |
| Payment | per-buyer/min | `checkout.py` |
| Refund request | per-buyer/min | `refunds.py` |
| Payout/withdrawal request | per-owner/min | `payouts.py`, `withdrawals.py` |
| AI endpoints | per-caller/min | `ai.py` (Phase 19) |
| Search | per-IP/min | `products.py`, `marketplace.py` (Phase 20) |
| Webhook | per-IP/min | `webhooks.py` (Phase 20 — defense-in-depth; signature verification is the real gate) |
| Location updates | per-driver | `location_service.py` |
| Chat messages | per-sender | `message_service.py` |
| Notifications (admin bulk) | per-admin | `notifications.py` |
| Driver offer actions | per-driver | `driver_offers.py` |

Suspicious-IP temporary restriction beyond per-endpoint rate limiting
(spec §51 — a cross-endpoint IP reputation system) is **not built** — the
per-endpoint limits above are the actual defense; a dedicated IP-
reputation/WAF layer is an infrastructure-level control (Cloudflare,
AWS WAF, fail2ban at the edge) that belongs at the reverse-proxy/CDN tier
this sandbox has no instance of, not inside the application. Bot
protection (spec §52) for public endpoints is the same story — a
CAPTCHA/challenge layer belongs in front of the app (Cloudflare Turnstile
or equivalent), not implemented in this codebase.

## 5. File uploads

`app/services/image_validation.py` — content-type allowlist (JPEG/PNG/
WEBP only) plus magic-byte sniffing so a relabelled executable can't slip
through on a client-declared `Content-Type` alone. Shared by every raw
upload endpoint that actually proxies bytes through this backend: product
images, delivery proof-of-delivery photos, chat attachments. **Not
re-encoded** — spec §49's "re-encode" (e.g. re-compress every uploaded
image server-side to strip any embedded exploit payload riding along with
otherwise-valid image bytes) is a real additional hardening step not
implemented; the magic-byte + allowlist check catches "this isn't
actually an image," not "this image contains a crafted payload for some
downstream image-processing library's own vulnerability."

Farmer verification documents and vehicle documents are **not** uploaded
through this backend at all — `FarmerDocument.file_url`/
`VehicleDocument.file_url` are client-supplied URLs (upload elsewhere,
hand this API the link), a Phase 11 architectural choice. This means
document files carry none of the above validation today; if that changes
to a real proxied upload, extend `image_validation.py`'s pattern to a
PDF/document-specific magic-byte set rather than building a second,
divergent check.

## 6. Financial data

- Raw payment-card data is **never stored** — this system has no card
  form anywhere; `MockPaymentProvider` is the only payment provider
  wired up (spec §184's explicit MVP scope), and a real provider
  integration (Click/Payme/Stripe-equivalent) would use that provider's
  own hosted checkout/tokenization, never touching this backend with raw
  PAN data.
- Financial amounts are `Decimal`-backed `Numeric(12,2)` throughout (never
  float) with one shared `ROUND_HALF_UP` convention
  (`commission_service.py::round_money`).
- The double-entry ledger (`financial_transactions`, Phase 10) is the
  single source of truth every wallet/payout/refund/reconciliation
  feature reads from; `FinancialAuditLog` (Phase 10) plus the generic
  `AuditLog` (Phase 11) give an append-only trail for payout/refund/
  settings/admin-account actions — see §Audit log below.
- The one credential-adjacent value this system stores (an admin's TOTP
  secret) is Fernet-encrypted at rest (`app/core/crypto.py`).

## 7. Audit log (spec §56)

`AuditLog` (Phase 11) — `admin_id`/`performed_by_user_id`, `action`,
`entity_type`/`entity_id`, `old_value`/`new_value` (JSONB), `ip_address`,
`user_agent`, `created_at`. Append-only: the repository exposes no
update/delete method for it. Written on every admin-mutating action this
project's phases have touched (user status changes, product moderation,
settings changes, admin account creation, and — Phase 20 — a
new-IP admin login). **Reauthentication for sensitive actions** (spec
§57/§109) is **not implemented** — a step-up auth challenge (re-enter
password/MFA code immediately before a specific high-stakes action, even
within an active session) is a real, larger feature than this phase's
remaining scope covers; documented as a deferred gap, not silently
skipped.

## 8. Consistency & idempotency (spec §118-126)

Reviewed, not rebuilt — every mechanism below shipped in an earlier
phase and is re-confirmed present here:

- **Stock**: `ProductRepository.lock_for_checkout()`'s `SELECT ... FOR
  UPDATE` in sorted-product-id order (Phase 7/12) — prevents both
  overselling and deadlocks under concurrent checkouts on overlapping
  carts.
- **Wallet balances**: every credit/debit in `WalletService` row-locks the
  wallet first (Phase 10) — prevents a negative-balance race between two
  concurrent debits.
- **Payment**: `idempotency_key` unique per buyer (Phase 10) — a retried
  `POST .../pay` with the same key returns the original `Payment`, never
  double-charges.
- **Webhook**: `(provider, event_id)` deduplication (Phase 10) — a
  provider's at-least-once retry semantics never double-process.
- **Refund/Payout**: state-machine guards (`REFUND_PENDING` ->
  `APPROVED`/`REJECTED` once; a payout retried past `payout_max_retries`
  is rejected, Phase 18) prevent double-processing the same request.
- **Ledger balance invariant**: every `FinancialTransaction` row names
  both `from_account` and `to_account` for the same amount (Phase 10's
  single-row double-entry design — see docs/database.md §13); daily
  reconciliation (`jobs.financial_reconciliation`, Phase 15) diffs
  order-derived vs. ledger-derived GMV and fires a CRITICAL alert on
  mismatch.

None of the above were exercised under actual concurrent load in this
phase (no live Postgres to run a real race against) — the mechanisms are
structurally correct (row locks, unique constraints, state-machine
guards) and were the deliberate design at the phase each shipped, but
"structurally sound" and "load-tested" are different claims; see
§Testing.

## 9. Transport & headers (spec §31-33)

- `SecurityHeadersMiddleware` (`app/core/middleware.py`, extended Phase
  20): `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`,
  `Referrer-Policy: strict-origin-when-cross-origin`,
  `Content-Security-Policy: default-src 'none'; frame-ancestors 'none'`
  (this process serves JSON + `/media` static files, never HTML it
  renders itself, so a maximally restrictive CSP is correct here — a
  separate Next.js frontend server needs its own CSP tuned for what it
  actually renders). `Strict-Transport-Security` is emitted only when
  `environment == "production"`.
- `infra/nginx/nginx.prod.conf` (Phase 20, new — the existing
  `nginx.conf` stays HTTP-only for local docker-compose dev,
  intentionally untouched): HTTP -> HTTPS 301 redirect, TLS 1.2+ only,
  HSTS at the edge too (belt-and-suspenders with the app-level header).
  **Not deployed anywhere** — no domain/certificate exists in this
  sandbox; this is the config a real deployment drops real cert paths
  into (see docs/DEPLOYMENT.md).
- A production boot now refuses to start if `jwt_secret_key` or
  `payment_webhook_secret` are still their insecure defaults
  (`app/main.py`, Phase 20) — verified: raises in-process when
  `ENVIRONMENT=production` with default secrets, boots normally with real
  ones or in dev/staging.

## 10. Standardized error codes (spec §27-28)

Every response follows `{"success": false, "error": {"code": ..., "message": ...}}`
(`app/main.py`'s three existing exception handlers, plus Phase 20's new
catch-all `Exception` handler for genuinely unhandled bugs — logs the
real stack trace server-side via `logger.error(..., exc_info=exc)`,
returns only `INTERNAL_ERROR` to the client, never a stack trace or
internal detail). Spec §28's named codes, mapped to what this codebase
actually raises:

| Spec code | This codebase |
|---|---|
| `AUTH_ERROR` | `AdminAuthError`, `UnauthorizedError`, etc. |
| `FORBIDDEN` | `ForbiddenError`, `InsufficientPermissionError` |
| `NOT_FOUND` | `*NotFoundError` (one per resource — `OrderNotFoundError`, etc.) |
| `VALIDATION_ERROR` | Pydantic validation -> `validation_error_handler` |
| `PAYMENT_FAILED` | `PaymentNotFoundError`/provider-decline path |
| `ORDER_INVALID` | `InvalidOrderTransitionError` |
| `DELIVERY_UNAVAILABLE` | `DeliverySearchNotFailedError`/no-driver paths |
| `INSUFFICIENT_BALANCE` | `InsufficientBalanceError` (wallet debit) |
| `RATE_LIMITED` | Every `*RateLimitError` (429) |
| `INTERNAL_ERROR` | The new catch-all handler (Phase 20) |

Deliberately **not** collapsed into exactly these 10 literal strings —
this codebase has ~150 specific `AppError` subclasses (`INSUFFICIENT_
BALANCE` vs. `PAYOUT_AMOUNT_TOO_HIGH` vs. `INVALID_REFUND_AMOUNT` are all
distinct, actionable-to-a-client codes), which is strictly more useful to
API consumers than 10 generic buckets; the table above shows the
generic-code umbrella each family falls under; see docs/api.md for the
full per-endpoint code list.

## 11. Testing status (honest)

| Test category | Status |
|---|---|
| Pure-logic unit tests | **Run live** — `tests/test_phase*_pure.py`, 59 passing as of Phase 19; Phase 20 adds no new pure-logic module (this phase is audit/hardening, not new business logic) |
| DB-dependent scenario tests | Written across every phase (`tests/test_phase*_*_db.py`), **never executed** — no live Postgres in this sandbox |
| IDOR/SQLi/XSS/CSRF penetration test | **Not executed** — no live target to attack; the code-level review above (§2-3) is a static-analysis-style pass, not a pentest |
| Race-condition/load test (spec §90-98, §118-119) | **Not executed** — no live Postgres/Redis/running server in this sandbox to generate concurrent load against |
| Dependency CVE scan | **Not executed live** — `pip-audit`/`npm audit` steps exist in `.github/workflows/ci.yml` but have never run (no CI runner attached); see docs/DEPLOYMENT.md for a manual pre-launch run instruction |
| Secret scanning | **Not executed live** — `.gitleaks.toml` + CI step authored, never run (same reason) |

This is not a checklist of things skipped out of laziness — it's the
honest, structural consequence of building 20 phases of a real backend in
a sandbox with no live database, no live cache, no internet-facing
instance, and (until this phase) no git repository at all. See
docs/DEPLOYMENT.md's launch-readiness section for exactly what a human
operator must run, in their own real environment, before this system
should take real traffic.
