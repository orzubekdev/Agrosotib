"""The full permission catalog and each fixed admin role's default grant set
(Phase 11 spec §2-3). Single source of truth — the migration's data seed,
`scripts/seed.py`, and any future "reset roles to defaults" admin action all
read from here instead of duplicating the list.

Codes follow a `resource.action` convention and, once shipped, are never
renamed (a stray `role_permissions` row referencing a renamed code would
silently stop meaning anything — see Permission.code's docstring).
"""

from app.models.enums import AdminRoleName

PERMISSIONS: dict[str, str] = {
    "dashboard.read": "View the admin dashboard and realtime stats",
    "users.read": "View any user's profile/detail",
    "users.update": "Edit a user's basic info",
    "users.block": "Activate/block/suspend a user account",
    "farmers.read": "View farmer profiles and documents",
    "farmers.verify": "Approve/reject/request documents from a farmer",
    "farmers.suspend": "Suspend/unsuspend a farmer",
    "drivers.read": "View driver profiles and documents",
    "drivers.verify": "Approve/reject a driver",
    "drivers.suspend": "Suspend/unsuspend a driver",
    "vehicles.read": "View driver vehicles",
    "vehicles.manage": "Activate/deactivate a driver vehicle",
    "products.read": "View products",
    "products.moderate": "Approve/reject/suspend a product listing",
    "categories.manage": "Create/update/delete product categories",
    "orders.read": "View orders",
    "orders.update": "Manually update an order",
    "orders.cancel": "Manually cancel an order",
    "deliveries.read": "View/monitor deliveries",
    "deliveries.reassign": "Reassign a delivery to a different driver",
    "payments.read": "View payments and payment attempts",
    "refunds.manage": "Approve/reject refund requests",
    "payouts.manage": "Approve/reject/process payouts",
    "wallets.read": "View farmer/driver/platform wallets",
    "transactions.read": "View the financial ledger",
    "reports.read": "View financial reports",
    "analytics.read": "View sales/user/driver/farmer/product/logistics analytics",
    "system.read": "View system health, failed jobs, failed events",
    "system.manage": "Retry a failed job or resolve a failed event",
    "audit_logs.read": "View the admin audit log",
    "support.read": "View support tickets",
    "support.manage": "Assign/reply/change status or priority on a ticket",
    "settings.manage": "Change platform settings",
    "feature_flags.manage": "Toggle feature flags",
    "admin_users.manage": "Create/edit admin accounts and roles",
    "export.run": "Export a report as CSV/XLSX",
    "search.read": "Use the admin global search",
    "analytics.financial": "View GMV/revenue/commission BI dashboards and financial reconciliation",
    "analytics.export": "Export an analytics/BI report (CSV/XLSX/PDF, incl. scheduled reports)",
    "analytics.alerts": "Manage analytics alert rules and acknowledge fired alerts",
    "dispatch.manage": "Operate the live dispatch panel — retry/assign/cancel, view dispatch logs",
    "pricing.manage": "Manage pricing rules, surge rules, and run the price/dispatch simulators",
    "disputes.manage": "Review and resolve payment disputes",
    "commission_rules.manage": "Manage commission rule table",
    "escrows.read": "View escrow holds and balances",
    "risk.read": "View fraud/risk scores and alerts",
    "risk.manage": "Restrict a user/order flagged by risk scoring",
    "ai.read": "Use the AI admin assistant and view AI-generated insights (read-only)",
    "buyers.verify": "Approve/reject a buyer's business verification",
    "experiments.manage": "Manage A/B test experiments and variants",
    "data_requests.manage": "Review and process user data export/deletion requests",
}

_ALL = set(PERMISSIONS)

_MODERATOR = {
    "dashboard.read",
    "users.read",
    "farmers.read",
    "farmers.verify",
    "drivers.read",
    "buyers.verify",
    "products.read",
    "products.moderate",
    "categories.manage",
    "support.read",
    "support.manage",
    "analytics.read",
    "search.read",
    "audit_logs.read",
    "risk.read",
    "risk.manage",
    "ai.read",
}

_FINANCE_MANAGER = {
    "dashboard.read",
    "users.read",
    "orders.read",
    "payments.read",
    "refunds.manage",
    "payouts.manage",
    "wallets.read",
    "transactions.read",
    "reports.read",
    "analytics.read",
    "analytics.financial",
    "search.read",
    "audit_logs.read",
    "disputes.manage",
    "commission_rules.manage",
    "escrows.read",
    "risk.read",
    "ai.read",
}

_LOGISTICS_MANAGER = {
    "dashboard.read",
    "drivers.read",
    "drivers.verify",
    "drivers.suspend",
    "vehicles.read",
    "vehicles.manage",
    "deliveries.read",
    "deliveries.reassign",
    "orders.read",
    "analytics.read",
    "search.read",
    "audit_logs.read",
    "dispatch.manage",
    "pricing.manage",
    "ai.read",
}

_SUPPORT_MANAGER = {
    "dashboard.read",
    "users.read",
    "orders.read",
    "support.read",
    "support.manage",
    "search.read",
    "data_requests.manage",
}

# ADMIN = everything except the four "operate the operators / the platform
# itself" powers (spec §4 reserves those, plus audit-logging them, as the
# genuinely sensitive operations) — experiments.manage joins this Phase 19
# (spec §36: only SUPER_ADMIN touches platform-level A/B config).
_ADMIN = _ALL - {
    "admin_users.manage",
    "settings.manage",
    "feature_flags.manage",
    "experiments.manage",
}

ROLE_DEFAULT_PERMISSIONS: dict[AdminRoleName, set[str]] = {
    AdminRoleName.SUPER_ADMIN: set(_ALL),
    AdminRoleName.ADMIN: _ADMIN,
    AdminRoleName.MODERATOR: _MODERATOR,
    AdminRoleName.FINANCE_MANAGER: _FINANCE_MANAGER,
    AdminRoleName.LOGISTICS_MANAGER: _LOGISTICS_MANAGER,
    AdminRoleName.SUPPORT_MANAGER: _SUPPORT_MANAGER,
}
