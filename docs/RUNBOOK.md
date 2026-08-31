# Agrosotib — Runbook

Phase 20 spec §195-197. Operational procedures for whoever is on call.
Written against the architecture as it exists — commands assume a real
deployed environment (staging or production), none of which exists in
this sandbox; this document is the procedure to follow once one does.

## Deploy

1. Merge to `develop` (staging) or `main` (production) via a reviewed PR.
2. CI (`.github/workflows/ci.yml`) runs lint -> tests -> security scan ->
   build automatically.
3. `develop` auto-deploys to staging; the pipeline runs a smoke test
   against it.
4. `main` requires the "production" GitHub Environment's manual approval
   gate before `deploy-production` runs.
5. After deploy, immediately check `GET /health` and `GET /ready` on the
   target environment, and watch the alert channel for 10-15 minutes
   (see §Post-deploy watch).

## Rollback (spec §128, §130)

**Application**: redeploy the previous image tag/commit SHA through the
same pipeline (`deploy-production` with a prior `github.sha`) — this
project's deploys are stateless container replacements, so rollback is
just "deploy an older build," not a special code path.

**Database migration**: every Alembic migration in this project ships
with a real, tested `downgrade()` (verified offline at every phase via
`alembic downgrade <rev>:base --sql`) — to roll back a migration:

```bash
alembic downgrade -1   # one step back
# or to a specific revision:
alembic downgrade <revision_id>
```

Before rolling back a migration that has already run against production
data with real rows in the new tables/columns, re-read that migration's
`downgrade()` — several of this project's migrations intentionally
destroy data on downgrade where the alternative is ambiguous (e.g. an
enum value added this phase, in use by real rows, is remapped to the
closest prior value before the enum type is rebumped — see any
`*_VALUES_BEFORE` migration for the exact remap). Take a fresh backup
immediately before running a production downgrade.

## Restart services

`docker compose restart backend` (or the equivalent for whatever
orchestrator production actually runs — Kubernetes `kubectl rollout
restart deployment/backend`, systemd `systemctl restart agrosotib-api`,
etc., once a hosting target is chosen). Celery workers/beat restart the
same way, separately from the API process.

## Inspect logs

`docker compose logs -f backend` locally; in production, wherever the
log-shipping target sends structured logs (once JSON logging is wired up
per docs/DEPLOYMENT.md §8). Every log line from this app's own loggers is
namespaced (`agrosotib.auth`, `agrosotib.startup`, etc.) — filter on that
prefix to separate app logs from the web server/proxy's own access logs.

## Handle a payment failure spike

1. Check `/admin/analytics/payment-failures` for the reason breakdown.
2. If concentrated on one failure reason (e.g. provider timeout), check
   the payment provider's own status page — this is a provider outage,
   not an app bug in most cases.
3. If `MockPaymentProvider` (staging/dev only) is somehow failing, check
   for a recent deploy that touched `payment_service.py`/
   `payment_provider.py` — this provider is deterministic and shouldn't
   fail spontaneously.
4. The `payment_failure_rate` alert rule (Phase 15/19) should already
   have fired to the admin notification feed — if it hasn't, check
   `jobs.analytics_alert_check` is actually running (see §Handle a queue
   failure below).

## Handle a ledger mismatch alert (CRITICAL)

This is the single highest-priority alert this system can fire — it
means order-derived and ledger-derived GMV disagree by more than
`reconciliation_tolerance_uzs` for some day.

1. Do **not** ignore or acknowledge-and-move-on; this indicates either a
   real bug in a money-moving code path or a data-integrity incident.
2. `POST /admin/finance/reconcile/order/{order_id}` for any order created
   on the mismatched day to find the specific unbalanced order (spec
   §112) — `ReconciliationService.check_order_balance()` asserts
   debit == credit for that one order and will raise with the specific
   discrepancy if it's unbalanced.
3. Check recent deploys for anything touching `payment_service.py`,
   `refund_service.py`, `payout_service.py`, `escrow_service.py`, or
   `ledger_service.py` — a ledger mismatch is almost always introduced by
   a change to one of these five files.
4. Once the root cause is identified and fixed, do **not** silently
   "correct" historical ledger rows — the ledger is meant to be
   append-only and immutable (spec §122); post a correcting entry
   instead, the same way a real accounting system would, and document
   the incident.

## Handle a queue/background-job failure

1. `GET /admin/system` (Phase 11) shows failed-job/failed-event counts;
   `GET /admin/system/jobs?status=FAILED` lists them individually.
2. Each `BackgroundJob` row records its own error — read it before
   retrying blindly.
3. `POST /admin/system/jobs/{id}/retry` for a transient failure (a
   dependency was briefly down); investigate before retrying a job that's
   failed repeatedly — Celery's own retry/backoff already handles the
   "transient blip" case automatically (spec §124), so a job that's still
   FAILED after Celery's own retries exhausted is a real problem, not
   noise.
4. `OutboxEvent` failures (the event/notification delivery path, distinct
   from Celery jobs) have their own dead-letter view —
   `GET /admin/events/failed`, `POST /admin/events/{id}/retry` or
   `/resolve` to acknowledge without retrying (spec §126).

## Handle a database connection failure

1. Check `/ready` — it will report `"database": "down"` distinctly from
   a Redis failure, so the on-call engineer doesn't have to guess which
   dependency is the actual problem.
2. Check the managed database provider's own status/incident page first
   — this is very rarely an application bug.
3. If connections are being refused due to pool exhaustion (not a
   provider outage), check for a recent deploy or traffic spike; the
   connection pool size is provider/deployment-config, not
   hardcoded in this app (see docs/DEPLOYMENT.md §5's pooling note).
4. The app itself never crashes on a DB outage — every request that needs
   the database will fail with a normal 500 (caught by the Phase 20
   catch-all handler, logged, returned as `INTERNAL_ERROR`) rather than
   taking the whole process down; `/health` (liveness) stays `200` even
   while `/ready` reports `503`, so an orchestrator correctly stops
   routing traffic here without needlessly restarting a process that
   isn't actually crashed.

## Restore from backup (spec §18, §179 — the drill to actually run)

1. Provision a scratch Postgres instance (never restore directly on top
   of a live database).
2. Restore the target backup into it.
3. `alembic upgrade head` against the restored instance — should be a
   no-op (`Already at head`) if the backup is reasonably current;
   otherwise it brings the restored schema up to the latest migration.
4. Spot-check row counts on `users`, `orders`, `payments`,
   `financial_transactions` against what's expected for that backup's
   timestamp.
5. Only after a successful drill does a backup count as verified — repeat
   this on a recurring schedule (quarterly, minimum), not just once
   before launch.

## Post-deploy watch (spec §197 — first 24 hours)

Watch, in order of how fast something can go wrong:

1. `/health`/`/ready` immediately after deploy.
2. Error rate (5xx count) for the first 15 minutes — the Phase 20
   catch-all handler logs every unhandled exception, so a spike shows up
   in logs even before a dedicated APM is wired up.
3. Payment success/failure rate for the first hour.
4. Order-completion and delivery-assignment rates for the first few
   hours — a regression in dispatch matching wouldn't show up as an
   error, just as orders quietly not getting drivers assigned.
5. The daily reconciliation job's next scheduled run (ledger mismatch is
   only checked once a day by default — don't assume "no alert yet"
   means "financially fine" within the first 24 hours specifically).

## Incident severity (spec §196)

| Severity | Definition | Example |
|---|---|---|
| P0 | Active data loss, security breach, or total outage | Database unreachable for all traffic; auth bypass discovered |
| P1 | Core flow broken for a meaningful share of users | Checkout/payment failing for one payment method; driver assignment stuck |
| P2 | Degraded but working | Elevated latency; a non-critical admin report failing |
| P3 | Cosmetic/low-impact | A wrong label in an analytics chart |

Every incident gets an owner, a status update in the team's incident
channel at declaration and resolution, and a postmortem for P0/P1 within
a few business days — what happened, why, what changes (code, process,
or monitoring) prevent a repeat.
