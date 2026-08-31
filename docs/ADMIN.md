# Agrosotib — Admin Panel

A topic-level guide. Full schema: docs/database.md §14, §22. Full
invariants: docs/business-logic.md §14, §22. Full endpoint list:
docs/api.md §15, §23.

## Identity & access

Admin accounts are a **separate identity system** from the marketplace's
phone+OTP `users` — email + bcrypt password, own JWT token family, own
refresh-token table. A legacy `User(role=ADMIN)` login path exists for
backward compatibility (grandfathered full access) but every admin
created since Phase 11 goes through the real `AdminUser`/`AdminRole`/
`Permission`/`RolePermission` tables.

**Six fixed roles**: `SUPER_ADMIN`, `ADMIN`, `MODERATOR`,
`FINANCE_MANAGER`, `LOGISTICS_MANAGER`, `SUPPORT_MANAGER` — a real,
editable `role_permissions` join table, not a hardcoded switch statement.
50+ permission codes, `resource.action` convention
(`app/core/permissions.py` is the single source of truth every seed
script and future "reset to defaults" action reads from).

**MFA** (Phase 19): optional TOTP per admin account, RFC 6238, no
external dependency. Spec §41's "mandatory MFA" is **not enforced** —
enrollment is available and working end-to-end
(`/admin/auth/mfa/enroll`/`confirm`/`disable`), but nothing currently
blocks a SUPER_ADMIN login without it. Making it mandatory is a policy
decision (which roles, grace period for existing accounts) rather than a
missing capability — flip it on by adding an `mfa_required` check to
`AdminAuthService.login()` once that policy is decided.

## What the admin panel manages

Users (search/filter/status), farmer/driver verification + documents,
product/category moderation, orders (full timeline, search, filter),
deliveries (live status, manual reassignment), finance (payments,
refunds, payouts/withdrawals, escrow, commission rules), disputes, risk
scores, platform settings, feature flags, A/B experiments, GDPR data
requests, audit log, system health/job monitoring, analytics (GMV,
revenue, funnel, retention, region, leaderboards, DAU/WAU/MAU,
abandoned-cart/checkout, zero-result search), scheduled reports.

## Frontend status — the one significant gap

The admin **Next.js app** (`admin/`) has real pages for everything built
through Phase 15: dashboard, users, farmers, drivers (+ performance),
products, categories, orders, deliveries, payments, refunds, analytics,
alerts, reports, support, complaints, announcements, system, settings,
audit. It has **no pages** for what Phases 16-19 added: dispatch/pricing
simulators, buyer management, disputes, escrow, commission rules, risk
scoring, AI assistant, MFA enrollment, data requests, experiments.
Backend-complete, frontend-deferred — consistent across four consecutive
phases, not an oversight of this phase specifically. Every one of those
gaps is a real, documented, tested (offline) API an admin frontend page
can be built against without any backend change.

## Audit trail

Every sensitive admin mutation writes an `AuditLog` row (`admin_id`,
`action`, `entity_type`/`entity_id`, `old_value`/`new_value`,
`ip_address`, `created_at`) — append-only, no update/delete path exists
on the repository. A new-IP admin login is logged the same way (Phase
19). Reauthentication-before-critical-action (spec §57) is **not
implemented** — see docs/SECURITY.md §7.

## Operating the admin panel day-to-day

See docs/RUNBOOK.md for incident procedures (payment failure spike,
ledger mismatch, queue failure, DB connection loss) — those are written
against the admin panel's own endpoints (`/admin/finance/reconcile/*`,
`/admin/system/jobs`, `/admin/events/failed`) as the tools an on-call
admin actually uses.
