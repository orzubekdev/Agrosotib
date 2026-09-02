"""Import every model so `Base.metadata` is complete for Alembic autogenerate
and so SQLAlchemy can resolve the string-based relationship() targets used
across modules."""

from app.models.address import Address
from app.models.admin_action import AdminAction
from app.models.admin_rbac import (
    AdminRefreshToken,
    AdminRole,
    AdminUser,
    Permission,
    RolePermission,
)
from app.models.ai_query_log import AIQueryLog
from app.models.analytics_alert import AnalyticsAlert, AnalyticsAlertRule
from app.models.analytics_event import AnalyticsEvent
from app.models.announcement import Announcement
from app.models.audit_log import AuditLog
from app.models.background_job import BackgroundJob
from app.models.base import Base
from app.models.buyer import BuyerProfile
from app.models.buyer_daily_metric import BuyerDailyMetric
from app.models.cart import Cart, CartItem
from app.models.commission_rule import CommissionRule
from app.models.complaint import Complaint
from app.models.conversation import Conversation, ConversationParticipant, Message
from app.models.daily_analytics import DailyAnalytics
from app.models.data_request import DataRequest
from app.models.delivery import DeliveryRequest, DriverAssignment, DriverOffer
from app.models.dispatch_log import DispatchLog
from app.models.dispute import Dispute
from app.models.driver import DriverLocation, DriverProfile, Vehicle, VehicleDocument
from app.models.driver_cooldown import DriverCooldown
from app.models.driver_daily_metric import DriverDailyMetric
from app.models.driver_location_history import DriverLocationHistory
from app.models.driver_session import DriverSession
from app.models.email_token import EmailToken
from app.models.escrow import Escrow
from app.models.experiment import Experiment, ExperimentAssignment, ExperimentVariant
from app.models.farmer import Farm, SellerProfile
from app.models.farmer_daily_metric import FarmerDailyMetric
from app.models.farmer_document import FarmerDocument
from app.models.favorite import Favorite
from app.models.financial_audit_log import FinancialAuditLog
from app.models.financial_daily_metric import FinancialDailyMetric
from app.models.gps_anomaly import GpsAnomaly
from app.models.hourly_metric import HourlyMetric
from app.models.inventory_transaction import InventoryTransaction
from app.models.invoice import Invoice
from app.models.ledger import FinancialTransaction
from app.models.message_attachment import MessageAttachment
from app.models.message_report import MessageReport
from app.models.metrics_dictionary import MetricDefinition
from app.models.notification import Notification
from app.models.notification_preference import NotificationPreference
from app.models.notification_template import NotificationTemplate
from app.models.notification_type_preference import NotificationTypePreference
from app.models.order import Order, OrderItem, OrderStatusHistory
from app.models.order_event import OrderEvent
from app.models.order_group import OrderGroup
from app.models.outbox_event import OutboxEvent
from app.models.payment import Payment, PaymentAttempt, PaymentWebhook, Transaction
from app.models.payout import Payout
from app.models.platform_setting import FeatureFlag, PlatformSetting
from app.models.pricing_rule import PricingRule, SurgeRule
from app.models.product import Product, ProductCategory, ProductImage
from app.models.product_bulk_import_job import ProductBulkImportJob
from app.models.product_daily_metric import ProductDailyMetric
from app.models.product_price_history import ProductPriceHistory
from app.models.product_price_tier import ProductPriceTier
from app.models.product_report import ProductReport
from app.models.product_review import ProductReview
from app.models.product_stock_alert import ProductStockAlert
from app.models.rating import Rating
from app.models.recurring_order import RecurringOrder
from app.models.refresh_token import RefreshToken
from app.models.refund import Refund
from app.models.region import Region
from app.models.region_daily_metric import RegionDailyMetric
from app.models.report_export import ReportExport
from app.models.rfq import Quote, Rfq
from app.models.risk_score import RiskScore
from app.models.scheduled_report import ScheduledReport
from app.models.search_history import SearchHistory
from app.models.stock_reservation import StockReservation
from app.models.support_ticket import SupportTicket
from app.models.support_ticket_note import SupportTicketNote
from app.models.user import User
from app.models.user_block import UserBlock
from app.models.user_device import UserDevice
from app.models.wallet import Wallet, WalletTransaction

__all__ = [
    "Base",
    "User",
    "SellerProfile",
    "Farm",
    "BuyerProfile",
    "DriverProfile",
    "Vehicle",
    "VehicleDocument",
    "DriverLocation",
    "Address",
    "ProductCategory",
    "Product",
    "ProductImage",
    "Cart",
    "CartItem",
    "Order",
    "OrderGroup",
    "OrderItem",
    "OrderStatusHistory",
    "DeliveryRequest",
    "DriverOffer",
    "DriverAssignment",
    "Payment",
    "Transaction",
    "Rating",
    "RefreshToken",
    "Notification",
    "Favorite",
    "Complaint",
    "AdminAction",
    "OutboxEvent",
    "OrderEvent",
    "NotificationPreference",
    "UserDevice",
    "DriverLocationHistory",
    "FinancialTransaction",
    "Wallet",
    "WalletTransaction",
    "Payout",
    "Refund",
    "FinancialAuditLog",
    "PaymentAttempt",
    "PaymentWebhook",
    "AdminRole",
    "Permission",
    "RolePermission",
    "AdminUser",
    "AdminRefreshToken",
    "AuditLog",
    "SupportTicket",
    "SupportTicketNote",
    "PlatformSetting",
    "FeatureFlag",
    "DailyAnalytics",
    "BackgroundJob",
    "ReportExport",
    "FarmerDocument",
    "StockReservation",
    "ProductReview",
    "ProductStockAlert",
    "SearchHistory",
    "DriverCooldown",
    "Conversation",
    "ConversationParticipant",
    "Message",
    "MessageAttachment",
    "MessageReport",
    "UserBlock",
    "NotificationTypePreference",
    "NotificationTemplate",
    "Announcement",
    "EmailToken",
    "AnalyticsEvent",
    "DriverSession",
    "Region",
    "DriverDailyMetric",
    "FarmerDailyMetric",
    "BuyerDailyMetric",
    "ProductDailyMetric",
    "RegionDailyMetric",
    "FinancialDailyMetric",
    "HourlyMetric",
    "AnalyticsAlertRule",
    "AnalyticsAlert",
    "ScheduledReport",
    "MetricDefinition",
    "PricingRule",
    "SurgeRule",
    "DispatchLog",
    "GpsAnomaly",
    "ProductPriceTier",
    "ProductReport",
    "ProductPriceHistory",
    "InventoryTransaction",
    "Rfq",
    "Quote",
    "RecurringOrder",
    "Invoice",
    "ProductBulkImportJob",
    "Escrow",
    "Dispute",
    "CommissionRule",
    "RiskScore",
    "AIQueryLog",
    "DataRequest",
    "Experiment",
    "ExperimentVariant",
    "ExperimentAssignment",
]
