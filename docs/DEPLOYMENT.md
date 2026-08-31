# Agrosotib — Deployment

Phase 20 spec §3-24, §58-70, §127-145, §182-190. Covers environments,
CI/CD, database operations, failure-mode handling, and what a human
operator must actually do — in their own real infrastructure, which this
sandbox does not have — before this system serves real traffic.

## 1. Environments

Three environments, separated by the `ENVIRONMENT` env var
(`development` / `staging` / `production`) read by `app/core/config.py`.
No code branches on environment except:

- `app/main.py` — refuses to boot in `production` with a still-default
  `jwt_secret_key`/`payment_webhook_secret`.
- `app/core/middleware.py::SecurityHeadersMiddleware` — emits HSTS only
  in `production`.

Everything else (rate limits, cache TTLs, escrow delay, etc.) is env-var
driven regardless of `ENVIRONMENT`'s value — there's no hidden
`if environment == "production"` scattered through business logic.
`.env.example` (root, and one per app — `backend/`, `frontend/`,
`admin/`, `infra/`) lists every variable with a safe placeholder; never a
real value. Each environment gets its own `.env` (never committed —
gitignored, Phase 20 spec §5) with real values injected by whatever
secret store the deploy target uses (see §4).

## 2. Local development

Unchanged from Phase 1: `docker-compose.yml` (backend, Postgres+PostGIS,
Redis, frontend, admin, nginx on port 80, HTTP-only) — `docker compose up`.
`backend/Dockerfile` now runs as a non-root user (Phase 20) but keeps
`--reload` and the full dev+test dependency set.

## 3. Git & branch strategy (spec §7-9)

This repository had no `.git` at all before Phase 20 — initialized as
part of this phase specifically to support the branch/PR/CI workflow the
spec requires. Strategy:

- `main` — production. Every commit here is (or was) deployed to
  production. Protected: no direct pushes, PR + review required, CI must
  pass.
- `develop` — staging. Feature branches merge here first; `develop`
  auto-deploys to staging (see the CI workflow).
- `feature/*` — one branch per unit of work, PR'd into `develop`.

**Branch protection rules** (`main`/`develop` requiring PR review, status
checks, no force-push) are a GitHub repository *setting*, not something
expressible in committed code — apply them in the repo's Settings ->
Branches once this repo has a GitHub remote. Nothing in this sandbox can
verify that setting exists, only document that it must be applied.

## 4. CI/CD pipeline

`.github/workflows/ci.yml` (Phase 20, new) implements spec §10's exact
flow: lint -> unit tests -> integration tests (real Postgres+Redis via
GitHub Actions service containers) -> security scan (`gitleaks` +
`pip-audit` + `npm audit`) -> build (production Docker image) -> deploy
staging (on `develop`) -> smoke test -> production approval (a GitHub
Environment with required reviewers — a repo setting, same caveat as
above) -> deploy production (on `main`).

**Honesty note**: this file is real, syntactically-valid workflow
configuration (validated with a YAML parser during authoring) — it has
never executed, because this sandbox has no GitHub remote attached to
this repository and therefore no Actions runner has ever picked it up.
`deploy-staging`/`deploy-production` are deliberately left as `TODO`
placeholder steps — this project has not yet chosen a hosting target
(a managed VM, Kubernetes, a PaaS), so there's no real deploy command to
write. Fill that in once the target is chosen; nothing upstream of it
changes.

## 5. Production database (spec §58-64)

- Use a managed PostgreSQL 15+/16 with the PostGIS extension (this
  project's `Address`/`Farm`/`DriverLocation` models use geography
  columns) — a managed offering (RDS, Cloud SQL, a managed Postgres
  provider) over self-hosting, for automated backups/failover/patching.
- **Connection pooling**: `app/core/database.py`'s `sessionmaker` uses
  SQLAlchemy's default `QueuePool`. For production, set explicit
  `pool_size`/`max_overflow`/`pool_timeout`/`pool_recycle` via the engine
  — not currently parameterized via env vars; add
  `db_pool_size`/`db_max_overflow`/`db_pool_timeout` settings and thread
  them into `create_engine()` before going live under real concurrent
  load. **Not done in this phase** — flagged as a concrete pre-launch
  TODO rather than guessed at with an arbitrary number with no load test
  to validate it against.
- **Index audit** (spec §60): reviewed, not rebuilt, across Phases
  16-20 — `orders(status)`, `orders(created_at)`, `payments(status)`,
  `users(role)`, `analytics_events(event_type, timestamp)`,
  `risk_scores(score)` and every FK column used in a hot lookup path are
  indexed; confirmed by reading each model rather than assumed (see
  docs/database.md §22 for the exact audit that found the two genuine
  gaps closed in Phase 19: `orders.created_at`, `payments.status`).
- **Slow query logging** (spec §61): enable at the Postgres level
  (`log_min_duration_statement = 500` or similar) — a server config, not
  application code; set it in the managed provider's parameter group or
  `postgresql.conf`.
- **N+1 queries** (spec §63): every list endpoint in this codebase uses
  explicit `select()` with `.options(selectinload(...))`/joins where a
  related object is needed in the same response (established from Phase
  2 onward) — not re-audited as a dedicated pass this phase; a query-
  count assertion in the (currently-unexecuted) DB test suite would be
  the concrete way to catch a regression here going forward.

## 6. Backup & disaster recovery (spec §15-20, §179)

**Not executable in this sandbox** (no live database to back up) —
documented here as the procedure a real deployment must implement and
actually test before launch:

- **Daily automated backup** — most managed Postgres providers offer this
  as a checkbox (point-in-time recovery + daily snapshots); if
  self-hosting, `pg_dump` on a cron, or `pg_basebackup` + WAL archiving
  for PITR.
- **Retention** (spec §16, configurable — a starting policy): daily
  backups kept 30 days, weekly kept 3 months, monthly kept 1 year.
- **Encryption at rest** (spec §17): enabled by default on every major
  managed-Postgres provider's backup storage; if self-hosting, encrypt
  the backup file/bucket (e.g. SSE-S3 or equivalent) before it leaves the
  database host.
- **Restore test** (spec §18, §179): **must be run against a real
  database before launch and on a recurring schedule after** — restore
  the latest backup into a scratch instance, run the app's own migration
  chain against it (`alembic upgrade head` should be a no-op if the
  backup is current), and verify row counts on `users`/`orders`/
  `products`/`payments`/`financial_transactions` roughly match what's
  expected. This is the single most important item in this whole
  document that this sandbox cannot do for you — a backup nobody has
  ever restored is not a backup, it's an assumption.
- **RPO/RTO** (spec §19): define these as actual numbers before launch,
  driven by the backup cadence chosen above — e.g. daily backups + WAL
  archiving gives an RPO in minutes; snapshot-only gives an RPO of up to
  24h. RTO depends on the chosen provider's restore-time SLA. Not filled
  in here because the concrete backup mechanism (which provider, which
  cadence) hasn't been chosen yet — fill in once it is.

## 7. Failure-mode behavior (spec §21-26) — reviewed, already correct

| Dependency | Behavior when unavailable |
|---|---|
| Redis | `MaintenanceModeMiddleware`/rate-limit checks/cache reads are wrapped in `try/except` that fail open or fail closed per call site (e.g. a failed maintenance-mode check defaults to "not in maintenance," never crashes the request) — reviewed across `otp_service.py`, `rate_limit_service.py`, cache-read call sites; none raise an unhandled exception if Redis is down |
| Background job queue (Celery) | Jobs retry via Celery's own retry/backoff; `jobs.*` failures land in `BackgroundJob(status=FAILED)`, visible at `/admin/system` for manual retry — no order/payment path blocks synchronously on a queue being up |
| Storage (S3/local) | Upload failures raise a clear `AppError` to the caller (retry is a client concern — no silent data loss); `StorageBackend.read()` failures are caught at each call site that isn't safety-critical (e.g. re-reading an already-processed CSV) |
| Payment provider | `MockPaymentProvider` is the only wired-up provider (spec §184 DON'T DO for this phase); a real provider integration must catch its own timeout/5xx and transition the payment to `FAILED` rather than leaving it `PENDING` forever — the state machine (`PaymentStatus`) already supports this, no code change needed when a real provider is added |
| Maps | `SimpleRoutingProvider` (haversine-based) has no external dependency at all — there is no live map API to fail; a future real routing-provider integration should fall back to this haversine calculation on timeout, matching the existing `CachedRoutingProvider` wrapper's shape |
| Notifications | `NotificationService.create()` is called from inside the same transaction as the business action it documents, but a failure there is swallowed/logged, never re-raised to fail the parent order/payment action — reviewed across every phase's notification call sites |

## 8. Monitoring, logging, alerting (spec §81-89)

- **Structured logging**: Python's `logging` module is used throughout
  (`logger = logging.getLogger("agrosotib.*")`) — **not yet configured
  to emit JSON** (spec §84). Add a JSON formatter
  (`python-json-logger` or a small custom `logging.Formatter`) at the
  root logger in production; this is a small, mechanical addition not
  made in this phase since it has no functional effect on the
  application itself, only log-shipping ergonomics.
- **Log levels**: `DEBUG` is never explicitly enabled anywhere in this
  codebase's own logger calls (every call site uses `.info`/`.warning`/
  `.error`) — set the root log level via `LOG_LEVEL` env var in
  production (`INFO` or higher), never `DEBUG`.
- **Log security** (spec §86): grepped every `logger.*` call site across
  the codebase for `password`/`token`/`secret`/card-adjacent field
  names — OTP codes are never logged (only phone + use_case, confirmed
  in `otp_service.py`), admin passwords are never logged, JWTs are never
  logged. AI query logs (Phase 19) mask phone/email patterns before
  persisting (`_mask()` in `ai_assistant_service.py`).
- **Application/error monitoring** (spec §82-83): no APM/error-tracking
  SaaS (Sentry, Datadog, etc.) is wired up — this needs a real account
  and a DSN/API key, i.e. infrastructure this sandbox can't provision.
  The catch-all exception handler (`app/main.py`, Phase 20) is the
  integration point: swap its `logger.error(...)` call for
  `sentry_sdk.capture_exception(exc)` (or equivalent) once a provider is
  chosen.
- **Alerting** (spec §88): the in-app `AnalyticsAlertService` (Phase 15,
  extended Phase 19) already covers payment-failure-rate,
  cancellation-rate, no-driver-rate, revenue/delivery-time swings,
  fraud-spike, ledger-mismatch, and queue-failure — evaluated on a
  schedule and surfaced to admins via notification + `/admin/alerts`.
  This is *in-application* alerting, not infrastructure alerting (disk
  full, DB connection failure) — that needs the managed database/hosting
  provider's own monitoring, or a metrics agent this sandbox has no
  target to install onto.
- **Uptime monitoring** (spec §89): `GET /health` (liveness) and
  `GET /ready` (readiness — checks DB + Redis reachability, Phase 20,
  new) exist for exactly this purpose — point an external uptime checker
  (UptimeRobot, a status-page provider, or the hosting platform's own
  health-check config) at `/health` once a real domain exists.

## 9. Load, stress & E2E testing (spec §90-126) — not executable here

No live Postgres/Redis/running server instance exists in this sandbox, so
none of spec §90-126's load/stress/E2E/security-penetration/race-
condition test items were executed. The DB-dependent scenario tests
written across every phase (`tests/test_phase*_*_db.py`) are the E2E test
*intent* — collected and verified for syntax correctness, never run
against a real database. A real pre-launch pass must:

1. Stand up a staging Postgres+Redis and run the full test suite
   (`pytest tests/`) — not just the pure subset this sandbox could run.
2. Run a load tool (k6, Locust, or similar) against staging at 100 ->
   500 -> 1k -> 2k -> 5k concurrent users per spec §90-92, watching
   `/ready`, DB connection pool saturation, and p95/p99 latency.
3. Run an authenticated security scan (OWASP ZAP or a manual pass) for
   IDOR/SQLi/XSS/CSRF/rate-limit bypass against staging.
4. Exercise the race-condition scenarios spec §118-119 names explicitly
   (concurrent checkout on limited stock, concurrent refund/payout
   requests) with real concurrent clients, not just the structural
   row-lock review in docs/SECURITY.md §8.

## 10. Production domain, DNS, third-party services (spec §134-140)

None of the following exist yet — each needs a real account/purchase
outside this sandbox:

- Production domain + DNS (A/AAAA/CNAME records pointing at the load
  balancer/reverse proxy).
- TLS certificate (Let's Encrypt via certbot, or the hosting provider's
  managed cert) — `infra/nginx/nginx.prod.conf` (Phase 20) is ready to
  receive one at the certbot-convention path.
- Transactional email provider (verification/reset/order/payment/refund/
  payout emails) — `EmailTokenService` currently logs what it would send
  (`MockEmailProvider`-equivalent, spec §136 DON'T DO for prior phases).
- SMS/OTP provider — `otp_providers.py`'s `DevOtpProvider` prints to logs;
  swap for a real SMS gateway via `OTP_PROVIDER` env var.
- Push notification provider (FCM/APNs) — device registry exists
  (`UserDevice`), the actual push-send integration doesn't.
- Maps API key — `SimpleRoutingProvider` needs no API key today; a real
  routing/geocoding provider would need one, restricted (HTTP referrer/IP
  allowlist) per spec §139.
- Production object storage (S3 or equivalent) — `S3StorageBackend`
  exists in `app/services/storage_backends.py` with a `NotImplementedError`
  stub for `read()` (spec §140 DON'T DO for prior phases); wire up real
  credentials + bucket policy (private by default, public only for
  already-moderated product images) before using it in production.

## 11. Launch checklist (spec §190) — status as of Phase 20

- [x] HTTPS *config* ready (`nginx.prod.conf`) — not deployed to a real
      domain
- [ ] Domain — not purchased/configured
- [x] Database schema + migrations — production-ready, index-audited
- [x] Redis usage — production-ready (cache/rate-limit/OTP patterns)
- [ ] Storage — `S3StorageBackend` stubbed, not wired to a real bucket
- [ ] Email — mock provider only
- [ ] OTP — dev provider only
- [ ] Maps — no external provider wired (haversine-only, which is fine to
      launch with, but is a deliberate scope choice, not "done")
- [x] Payment architecture — provider-agnostic, `MockPaymentProvider` only
      (real provider integration is explicitly out of scope, spec §184)
- [x] Webhook security — signature + idempotency + rate limit
- [x] Notifications architecture — in-app + push-registry ready, no real
      push/SMS/email sender wired
- [ ] Monitoring — no APM/error-tracking SaaS connected
- [ ] Logging — not yet JSON-structured
- [ ] Backups — no live database to back up in this sandbox
- [ ] Restore test — blocked on the above
- [x] CI/CD — authored, never executed (no GitHub remote/runner attached)
- [x] Security scanning config — authored (`gitleaks`, `pip-audit`), never
      executed
- [ ] Load test — not executable in this sandbox
- [ ] E2E tests — written, never run against a real database
- [x] Admin MFA — implemented (Phase 19)
- [x] RBAC — implemented, permission-audited
- [ ] Privacy Policy / Terms / Refund Policy — drafted this phase
      (`docs/policies/`), **not legally reviewed**
- [x] Support system — support-ticket system exists (Phase 14)
- [x] Error pages — API returns the standard JSON envelope for
      404/403/422/500/503; a frontend-rendered 404/403/500/503 *page*
      is the Next.js apps' responsibility, not audited here
- [x] Analytics — extensive (Phases 15, 19)
- [x] Fraud detection — rule-based (Phase 19)
- [x] Financial reconciliation — daily job + alert (Phase 15)

**Bottom line**: the codebase is production-*architected* — every pattern
spec §1-202 asks for (idempotency, row-locking, RBAC, audit trails,
graceful degradation, rate limiting, structured error codes) is real,
inspectable code, not a promise. What remains before an actual public
launch is entirely outside what a sandbox without live infrastructure can
do: provision the real database/cache/storage/email/SMS/domain, run this
project's own test suite and a load tool against them, and execute a
restore drill. See docs/RUNBOOK.md for the step-by-step once that
infrastructure exists.
