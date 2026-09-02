"""Aggregates all v1 routers. Sub-routers are added phase by phase
(auth in Phase 3, farmer in Phase 4, buyer in Phase 5, products/cart in
Phase 6, orders in Phase 7, driver/logistics in Phase 8, ...).
"""

from fastapi import APIRouter, Depends

from app.api.v1.admin_alerts import router as admin_alerts_router
from app.api.v1.admin_analytics import router as admin_analytics_router
from app.api.v1.admin_audit_logs import router as admin_audit_logs_router
from app.api.v1.admin_auth import admin_users_router as admin_users_manage_router
from app.api.v1.admin_auth import router as admin_auth_router
from app.api.v1.admin_buyers import router as admin_buyers_router
from app.api.v1.admin_categories import router as admin_categories_router
from app.api.v1.admin_commission_rules import router as admin_commission_rules_router
from app.api.v1.admin_communication import router as admin_communication_router
from app.api.v1.admin_dashboard import router as admin_dashboard_router
from app.api.v1.admin_dispatch import router as admin_dispatch_router
from app.api.v1.admin_drivers import deliveries_router as admin_deliveries_router
from app.api.v1.admin_drivers import router as admin_drivers_router
from app.api.v1.admin_escrows import router as admin_escrows_router
from app.api.v1.admin_experiments import router as admin_experiments_router
from app.api.v1.admin_farmers import router as admin_farmers_router
from app.api.v1.admin_finance import router as admin_finance_router
from app.api.v1.admin_orders import router as admin_orders_router
from app.api.v1.admin_pricing import router as admin_pricing_router
from app.api.v1.admin_products import router as admin_products_router
from app.api.v1.admin_reports import router as admin_reports_router
from app.api.v1.admin_risk import router as admin_risk_router
from app.api.v1.admin_scheduled_reports import router as admin_scheduled_reports_router
from app.api.v1.admin_search import router as admin_search_router
from app.api.v1.admin_settings import router as admin_settings_router
from app.api.v1.admin_support import admin_router as admin_support_router
from app.api.v1.admin_support import router as support_router
from app.api.v1.admin_system import router as admin_system_router
from app.api.v1.admin_users import router as admin_users_router
from app.api.v1.ai import router as ai_router
from app.api.v1.attachments import router as attachments_router
from app.api.v1.auth import router as auth_router
from app.api.v1.buyer import router as buyer_router
from app.api.v1.buyer_analytics import router as buyer_analytics_router
from app.api.v1.buyer_checkout import router as buyer_checkout_router
from app.api.v1.buyer_orders import group_router as buyer_order_groups_router
from app.api.v1.buyer_orders import router as buyer_orders_router
from app.api.v1.cart import router as cart_router
from app.api.v1.categories import router as categories_router
from app.api.v1.checkout import router as checkout_router
from app.api.v1.complaints import admin_router as admin_complaints_router
from app.api.v1.complaints import router as complaints_router
from app.api.v1.conversations import messages_router
from app.api.v1.conversations import router as conversations_router
from app.api.v1.data_requests import admin_router as admin_data_requests_router
from app.api.v1.data_requests import router as data_requests_router
from app.api.v1.devices import router as devices_router
from app.api.v1.disputes import admin_router as admin_disputes_router
from app.api.v1.disputes import my_disputes_router
from app.api.v1.disputes import router as disputes_router
from app.api.v1.driver import router as driver_router
from app.api.v1.driver_analytics import router as driver_analytics_router
from app.api.v1.driver_deliveries import current_router as driver_current_delivery_router
from app.api.v1.driver_deliveries import router as driver_deliveries_router
from app.api.v1.driver_offers import router as driver_offers_router
from app.api.v1.driver_vehicles import router as driver_vehicles_router
from app.api.v1.events import admin_router as admin_events_router
from app.api.v1.events import router as events_router
from app.api.v1.farmer import public_router as public_farmer_router
from app.api.v1.farmer import router as farmer_router
from app.api.v1.farmer_analytics import router as farmer_analytics_router
from app.api.v1.farmer_documents import router as farmer_documents_router
from app.api.v1.farmer_orders import router as farmer_orders_router
from app.api.v1.farmer_products import router as farmer_products_router
from app.api.v1.farmer_rfqs import router as farmer_rfqs_router
from app.api.v1.favorites import router as favorites_router
from app.api.v1.invoices import router as invoices_router
from app.api.v1.marketplace import router as marketplace_router
from app.api.v1.notification_preferences import router as notification_preferences_router
from app.api.v1.notifications import router as notifications_router
from app.api.v1.payments import admin_router as admin_payments_router
from app.api.v1.payouts import admin_router as admin_payouts_router
from app.api.v1.payouts import router as payouts_router
from app.api.v1.products import router as products_router
from app.api.v1.ratings import router as ratings_router
from app.api.v1.recurring_orders import router as recurring_orders_router
from app.api.v1.refunds import admin_router as admin_refunds_router
from app.api.v1.refunds import my_refunds_router
from app.api.v1.refunds import router as refunds_router
from app.api.v1.reviews import order_router as order_reviews_router
from app.api.v1.reviews import product_router as product_reviews_router
from app.api.v1.reviews import review_router as reviews_router
from app.api.v1.rfqs import quotes_router
from app.api.v1.rfqs import router as rfqs_router
from app.api.v1.search_history import router as search_history_router
from app.api.v1.stock_alerts import buyer_router as buyer_stock_alerts_router
from app.api.v1.stock_alerts import product_router as product_stock_alerts_router
from app.api.v1.tracking import admin_router as admin_realtime_router
from app.api.v1.tracking import router as tracking_router
from app.api.v1.transactions import admin_router as admin_transactions_router
from app.api.v1.transactions import router as transactions_router
from app.api.v1.wallets import admin_router as admin_wallets_router
from app.api.v1.wallets import router as wallets_router
from app.api.v1.webhooks import router as webhooks_router
from app.api.v1.withdrawals import router as withdrawals_router
from app.api.v1.ws import router as ws_router
from app.core.dependencies import require_driver_logistics_enabled

# Phase 25 — applied to every router that is entirely about the driver/
# delivery marketplace, so the whole thing 404s in one place when
# DRIVER_LOGISTICS_ENABLED=false, without touching each endpoint. A handful
# of driver-specific *endpoints* embedded inside otherwise-generic routers
# (buyer_orders.py, payouts.py, wallets.py) apply this same dependency
# individually instead — see docs/PHASE_25_DRIVER_DORMANCY.md.
_driver_gate = [Depends(require_driver_logistics_enabled)]

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth_router)
api_router.include_router(farmer_router)
api_router.include_router(public_farmer_router)
api_router.include_router(admin_farmers_router)
api_router.include_router(buyer_router)
api_router.include_router(favorites_router)
api_router.include_router(admin_buyers_router)
api_router.include_router(farmer_products_router)
api_router.include_router(products_router)
api_router.include_router(categories_router)
api_router.include_router(cart_router)
api_router.include_router(buyer_checkout_router)
api_router.include_router(buyer_orders_router)
api_router.include_router(buyer_order_groups_router)
api_router.include_router(farmer_orders_router)
api_router.include_router(driver_router, dependencies=_driver_gate)
api_router.include_router(driver_vehicles_router, dependencies=_driver_gate)
api_router.include_router(driver_offers_router, dependencies=_driver_gate)
api_router.include_router(driver_deliveries_router, dependencies=_driver_gate)
api_router.include_router(driver_current_delivery_router, dependencies=_driver_gate)
api_router.include_router(admin_drivers_router, dependencies=_driver_gate)
api_router.include_router(admin_deliveries_router, dependencies=_driver_gate)
api_router.include_router(admin_dispatch_router, dependencies=_driver_gate)
api_router.include_router(admin_pricing_router)
api_router.include_router(ratings_router)
api_router.include_router(notifications_router)
api_router.include_router(notification_preferences_router)
api_router.include_router(devices_router)
api_router.include_router(events_router)
api_router.include_router(admin_events_router)
api_router.include_router(tracking_router)
# Phase 25: this admin dashboard is predominantly driver-dispatch monitoring
# (drivers_online/drivers_busy/searching_deliveries) — gated as a whole
# rather than reshaping AdminRealtimeSummaryRead for two generic fields.
api_router.include_router(admin_realtime_router, dependencies=_driver_gate)
api_router.include_router(webhooks_router)
api_router.include_router(refunds_router)
api_router.include_router(my_refunds_router)
api_router.include_router(admin_refunds_router)
api_router.include_router(payouts_router)
api_router.include_router(admin_payouts_router)
api_router.include_router(wallets_router)
api_router.include_router(admin_wallets_router)
api_router.include_router(transactions_router)
api_router.include_router(admin_transactions_router)
api_router.include_router(admin_payments_router)
api_router.include_router(admin_finance_router)
api_router.include_router(ws_router)

# --- Phase 11: admin panel, RBAC & platform management ----------------------
api_router.include_router(admin_auth_router)
api_router.include_router(admin_users_manage_router)
api_router.include_router(admin_dashboard_router)
api_router.include_router(admin_users_router)
api_router.include_router(admin_search_router)
api_router.include_router(admin_categories_router)
api_router.include_router(admin_products_router)
api_router.include_router(admin_orders_router)
api_router.include_router(admin_analytics_router)
api_router.include_router(admin_reports_router)
api_router.include_router(support_router)
api_router.include_router(admin_support_router)
api_router.include_router(admin_audit_logs_router)
api_router.include_router(admin_settings_router)
api_router.include_router(admin_system_router)
api_router.include_router(farmer_documents_router)

# --- Phase 12: marketplace, search, cart & checkout engine -------------------
# (buyer_order_groups_router already registered above — its new POST
# .../pay route (added this phase) lives on that same router instance)
api_router.include_router(marketplace_router)
api_router.include_router(checkout_router)
api_router.include_router(product_reviews_router)
api_router.include_router(order_reviews_router)
api_router.include_router(reviews_router)
api_router.include_router(product_stock_alerts_router)
api_router.include_router(buyer_stock_alerts_router)
api_router.include_router(search_history_router)

# --- Phase 13: driver marketplace & smart dispatch engine --------------------
api_router.include_router(complaints_router)
api_router.include_router(admin_complaints_router)

# --- Phase 14: communication, chat, notifications & support ------------------
api_router.include_router(conversations_router)
api_router.include_router(messages_router)
api_router.include_router(attachments_router)
api_router.include_router(admin_communication_router)

# --- Phase 15: analytics, BI & business intelligence --------------------------
api_router.include_router(admin_alerts_router)
api_router.include_router(admin_scheduled_reports_router)
api_router.include_router(driver_analytics_router, dependencies=_driver_gate)
api_router.include_router(farmer_analytics_router)
api_router.include_router(buyer_analytics_router)

# --- Phase 17: marketplace, product discovery & B2B ordering engine ----------
api_router.include_router(rfqs_router)
api_router.include_router(quotes_router)
api_router.include_router(farmer_rfqs_router)
api_router.include_router(recurring_orders_router)
api_router.include_router(invoices_router)

# --- Phase 18: payment, wallet, escrow & financial system --------------------
api_router.include_router(disputes_router)
api_router.include_router(my_disputes_router)
api_router.include_router(admin_disputes_router)
api_router.include_router(withdrawals_router)

# --- Phase 19: admin panel, analytics, AI & platform intelligence -----------
api_router.include_router(admin_risk_router)
api_router.include_router(ai_router)
api_router.include_router(admin_escrows_router)
api_router.include_router(admin_commission_rules_router)
api_router.include_router(data_requests_router)
api_router.include_router(admin_data_requests_router)
api_router.include_router(admin_experiments_router)
