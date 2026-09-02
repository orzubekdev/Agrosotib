"""Application-level errors that map directly onto the API's standard error
envelope (docs/api.md §11 / Phase 3 spec §19):

    {"success": false, "error": {"code": "INVALID_OTP", "message": "..."}}

Raise these from services; `app.main` registers a single exception handler
that turns any `AppError` into the envelope above with the right HTTP status.
"""


class AppError(Exception):
    status_code: int = 400
    code: str = "APP_ERROR"

    def __init__(self, message: str, *, code: str | None = None, status_code: int | None = None):
        self.message = message
        if code is not None:
            self.code = code
        if status_code is not None:
            self.status_code = status_code
        super().__init__(message)


class InvalidPhoneError(AppError):
    status_code = 400
    code = "INVALID_PHONE"


class OtpRateLimitError(AppError):
    status_code = 429
    code = "OTP_RATE_LIMIT"


class OtpExpiredError(AppError):
    status_code = 400
    code = "OTP_EXPIRED"


class InvalidOtpError(AppError):
    status_code = 400
    code = "INVALID_OTP"


class OtpTooManyAttemptsError(AppError):
    status_code = 429
    code = "OTP_TOO_MANY_ATTEMPTS"


class AccountDisabledError(AppError):
    status_code = 403
    code = "ACCOUNT_DISABLED"


class InvalidTokenError(AppError):
    status_code = 401
    code = "INVALID_TOKEN"


class TokenExpiredError(AppError):
    status_code = 401
    code = "TOKEN_EXPIRED"


class InvalidRefreshTokenError(AppError):
    status_code = 401
    code = "INVALID_REFRESH_TOKEN"


class ForbiddenError(AppError):
    status_code = 403
    code = "FORBIDDEN"


class UnauthorizedError(AppError):
    status_code = 401
    code = "UNAUTHORIZED"


class InvalidRoleError(AppError):
    status_code = 400
    code = "INVALID_ROLE"


class SellerNotFoundError(AppError):
    status_code = 404
    code = "SELLER_NOT_FOUND"


class FarmNotFoundError(AppError):
    status_code = 404
    code = "FARM_NOT_FOUND"


class SellerNotApprovedError(AppError):
    status_code = 403
    code = "SELLER_NOT_APPROVED"


class SellerSuspendedError(AppError):
    status_code = 403
    code = "SELLER_SUSPENDED"


class InvalidLocationError(AppError):
    status_code = 400
    code = "INVALID_LOCATION"


class InvalidAreaError(AppError):
    status_code = 400
    code = "INVALID_AREA"


class BuyerNotFoundError(AppError):
    status_code = 404
    code = "BUYER_NOT_FOUND"


class AddressNotFoundError(AppError):
    status_code = 404
    code = "ADDRESS_NOT_FOUND"


class FavoriteNotFoundError(AppError):
    status_code = 404
    code = "FAVORITE_NOT_FOUND"


class ProductNotFoundError(AppError):
    status_code = 404
    code = "PRODUCT_NOT_FOUND"


class InvalidBusinessTypeError(AppError):
    status_code = 400
    code = "INVALID_BUSINESS_TYPE"


class BuyerSuspendedError(AppError):
    status_code = 403
    code = "BUYER_SUSPENDED"


class DuplicateFavoriteError(AppError):
    """Documented in the API's error taxonomy; FavoriteService itself takes
    the idempotent path (spec §16 — "eng yaxshi UX") so a client normally
    never sees this. Kept for callers that legitimately need strict 409
    semantics, and for the race-condition fallback in FavoriteService."""

    status_code = 409
    code = "DUPLICATE_FAVORITE"


class ProductInactiveError(AppError):
    status_code = 400
    code = "PRODUCT_INACTIVE"


class ProductOutOfStockError(AppError):
    status_code = 400
    code = "PRODUCT_OUT_OF_STOCK"


class InvalidQuantityError(AppError):
    status_code = 400
    code = "INVALID_QUANTITY"


class QuantityTooLowError(AppError):
    status_code = 400
    code = "QUANTITY_TOO_LOW"


class QuantityTooHighError(AppError):
    status_code = 400
    code = "QUANTITY_TOO_HIGH"


class CategoryNotFoundError(AppError):
    status_code = 404
    code = "CATEGORY_NOT_FOUND"


class ImageTooLargeError(AppError):
    status_code = 400
    code = "IMAGE_TOO_LARGE"


class InvalidImageTypeError(AppError):
    status_code = 400
    code = "INVALID_IMAGE_TYPE"


class ImageNotFoundError(AppError):
    """Not in Phase 6's own error list but needed: DELETE on an unknown
    image_id must 404 with something more specific than PRODUCT_NOT_FOUND."""

    status_code = 404
    code = "IMAGE_NOT_FOUND"


class CartItemNotFoundError(AppError):
    status_code = 404
    code = "CART_ITEM_NOT_FOUND"


class CartEmptyError(AppError):
    status_code = 400
    code = "CART_EMPTY"


class PriceChangedError(AppError):
    status_code = 409
    code = "PRICE_CHANGED"


class OrderNotFoundError(AppError):
    status_code = 404
    code = "ORDER_NOT_FOUND"


class OrderGroupNotFoundError(AppError):
    status_code = 404
    code = "ORDER_GROUP_NOT_FOUND"


class InvalidOrderTransitionError(AppError):
    status_code = 400
    code = "INVALID_ORDER_TRANSITION"


class InvalidCancellationError(AppError):
    """Cancellation requested from a status that no longer permits it
    (Phase 7 spec §22 — PREPARING/PICKED_UP/IN_TRANSIT/DELIVERED reject)."""

    status_code = 400
    code = "INVALID_CANCELLATION"


class DeliveryAddressRequiredError(AppError):
    """FARMER_DELIVERY/AGROSOTIB_DRIVER need a buyer delivery address;
    PICKUP doesn't (Phase 7 spec §4/§9)."""

    status_code = 400
    code = "DELIVERY_ADDRESS_REQUIRED"


class DeliveryMethodNotSupportedError(AppError):
    """Requested delivery method isn't offered by one of the cart's products
    (Phase 7 spec §5.11 — delivery/pickup availability mismatch)."""

    status_code = 400
    code = "DELIVERY_METHOD_NOT_SUPPORTED"


class FarmerAddressNotFoundError(AppError):
    """No resolvable pickup location for one of the cart's farmers (neither
    the product's farm nor the farmer's own account has an address)."""

    status_code = 400
    code = "FARMER_ADDRESS_NOT_FOUND"


class PaymentNotFoundError(AppError):
    status_code = 404
    code = "PAYMENT_NOT_FOUND"


class PaymentAlreadyPaidError(AppError):
    status_code = 400
    code = "PAYMENT_ALREADY_PAID"


class PaymentNotRetryableError(AppError):
    status_code = 400
    code = "PAYMENT_NOT_RETRYABLE"


class DriverLogisticsDisabledError(AppError):
    """The whole driver/delivery marketplace is off (Phase 25 —
    DRIVER_LOGISTICS_ENABLED=false). 404, not 403: an unauthenticated caller,
    a buyer, a seller, and an admin all get exactly this response — the
    route isn't "forbidden," it isn't live yet."""

    status_code = 404
    code = "DRIVER_LOGISTICS_DISABLED"


class DriverNotFoundError(AppError):
    status_code = 404
    code = "DRIVER_NOT_FOUND"


class DriverNotApprovedError(AppError):
    status_code = 403
    code = "DRIVER_NOT_APPROVED"


class InvalidDriverStatusTransitionError(AppError):
    status_code = 400
    code = "INVALID_DRIVER_STATUS_TRANSITION"


class DriverHasActiveDeliveryError(AppError):
    """Can't go OFFLINE (or otherwise stop being reachable) while BUSY/
    ON_DELIVERY (Phase 8 spec §4)."""

    status_code = 400
    code = "DRIVER_HAS_ACTIVE_DELIVERY"


class VehicleNotFoundError(AppError):
    status_code = 404
    code = "VEHICLE_NOT_FOUND"


class VehicleDocumentNotFoundError(AppError):
    status_code = 404
    code = "VEHICLE_DOCUMENT_NOT_FOUND"


class DuplicatePlateNumberError(AppError):
    status_code = 409
    code = "DUPLICATE_PLATE_NUMBER"


class DeliveryRequestNotFoundError(AppError):
    status_code = 404
    code = "DELIVERY_REQUEST_NOT_FOUND"


class DeliveryAlreadyAssignedError(AppError):
    """Race-condition guard (Phase 8 spec §23) — a second driver's ACCEPT
    loses the row-locked race to be the one who gets the assignment."""

    status_code = 409
    code = "DELIVERY_ALREADY_ASSIGNED"


class InvalidDeliveryTransitionError(AppError):
    status_code = 400
    code = "INVALID_DELIVERY_TRANSITION"


class OfferNotFoundError(AppError):
    status_code = 404
    code = "OFFER_NOT_FOUND"


class OfferNotRespondableError(AppError):
    """Offer isn't SENT any more (already responded to, expired, or
    cancelled because another driver was assigned first)."""

    status_code = 400
    code = "OFFER_NOT_RESPONDABLE"


class VehicleCapacityExceededError(AppError):
    status_code = 400
    code = "VEHICLE_CAPACITY_EXCEEDED"


class NoActiveVehicleError(AppError):
    """Driver has no active, capacity-sufficient, document-valid vehicle —
    can't go AVAILABLE or receive offers without one (Phase 8 spec §15)."""

    status_code = 400
    code = "NO_ACTIVE_VEHICLE"


class InvalidDeliveryCodeError(AppError):
    status_code = 400
    code = "INVALID_DELIVERY_CODE"


class DeliveryCodeAttemptsExceededError(AppError):
    status_code = 429
    code = "DELIVERY_CODE_ATTEMPTS_EXCEEDED"


class DeliveryAssignmentNotFoundError(AppError):
    status_code = 404
    code = "DELIVERY_ASSIGNMENT_NOT_FOUND"


class InvalidRatingError(AppError):
    """Order not COMPLETED yet, or the target user isn't part of this order
    (spec §40-41)."""

    status_code = 400
    code = "INVALID_RATING"


class DuplicateRatingError(AppError):
    status_code = 409
    code = "DUPLICATE_RATING"


class LocationRateLimitError(AppError):
    status_code = 429
    code = "LOCATION_RATE_LIMIT"


class LocationNotAllowedError(AppError):
    """An OFFLINE driver has no business pushing location updates (spec §10)."""

    status_code = 400
    code = "LOCATION_NOT_ALLOWED"


class OfferRateLimitError(AppError):
    status_code = 429
    code = "OFFER_RATE_LIMIT"


class NotificationNotFoundError(AppError):
    status_code = 404
    code = "NOTIFICATION_NOT_FOUND"


class DeviceNotFoundError(AppError):
    status_code = 404
    code = "DEVICE_NOT_FOUND"


class ChannelNotAuthorizedError(AppError):
    """WebSocket subscribe request for a channel the connected user has no
    business seeing (Phase 9 spec §12) — e.g. a buyer trying to subscribe to
    another buyer's `order:{id}` channel."""

    status_code = 403
    code = "CHANNEL_NOT_AUTHORIZED"


class WebSocketAuthError(AppError):
    status_code = 401
    code = "WEBSOCKET_AUTH_ERROR"


class NotificationRateLimitError(AppError):
    status_code = 429
    code = "NOTIFICATION_RATE_LIMIT"


# --- Phase 10: payment, wallet & financial ledger --------------------------


class InvalidWebhookSignatureError(AppError):
    status_code = 401
    code = "INVALID_WEBHOOK_SIGNATURE"


class UnknownPaymentProviderError(AppError):
    status_code = 404
    code = "UNKNOWN_PAYMENT_PROVIDER"


class DuplicateWebhookEventError(AppError):
    """Not actually an error path the caller should surface as a failure —
    a webhook retried by the provider is expected and should 2xx (spec
    §13) — but modeled as an exception so `PaymentService.handle_webhook`
    has one clean way to short-circuit "nothing to do here"."""

    status_code = 200
    code = "WEBHOOK_ALREADY_PROCESSED"


class WalletNotFoundError(AppError):
    status_code = 404
    code = "WALLET_NOT_FOUND"


class InsufficientBalanceError(AppError):
    status_code = 400
    code = "INSUFFICIENT_BALANCE"


class PayoutNotFoundError(AppError):
    status_code = 404
    code = "PAYOUT_NOT_FOUND"


class PayoutAmountTooLowError(AppError):
    status_code = 400
    code = "PAYOUT_AMOUNT_TOO_LOW"


class InvalidPayoutAmountError(AppError):
    status_code = 400
    code = "INVALID_PAYOUT_AMOUNT"


class RefundNotFoundError(AppError):
    status_code = 404
    code = "REFUND_NOT_FOUND"


class InvalidRefundAmountError(AppError):
    status_code = 400
    code = "INVALID_REFUND_AMOUNT"


class RefundAmountExceedsPaidError(AppError):
    """Single-request amount, or the cumulative total across every refund
    already made for this payment, would exceed what the buyer actually
    paid (spec §36)."""

    status_code = 400
    code = "REFUND_AMOUNT_EXCEEDS_PAID"


class DuplicateRefundError(AppError):
    status_code = 409
    code = "DUPLICATE_REFUND"


class RefundNotApprovableError(AppError):
    status_code = 400
    code = "REFUND_NOT_APPROVABLE"


class RefundWindowExpiredError(AppError):
    status_code = 400
    code = "REFUND_WINDOW_EXPIRED"


class PaymentRateLimitError(AppError):
    status_code = 429
    code = "PAYMENT_RATE_LIMIT"


class RefundRateLimitError(AppError):
    status_code = 429
    code = "REFUND_RATE_LIMIT"


class PayoutRateLimitError(AppError):
    status_code = 429
    code = "PAYOUT_RATE_LIMIT"


class FinancialLedgerMismatchError(AppError):
    """Debit total != credit total for one order's ledger entries, or a
    provider-vs-internal reconciliation mismatch (spec §48, §69)."""

    status_code = 500
    code = "FINANCIAL_LEDGER_MISMATCH"


class PaymentReconciliationError(AppError):
    status_code = 500
    code = "PAYMENT_RECONCILIATION_ERROR"


class DriverSuspendedError(AppError):
    status_code = 403
    code = "DRIVER_SUSPENDED"


# --- Phase 11: admin panel, RBAC & platform management ----------------------


class AdminAuthError(AppError):
    """Wrong email/password, or an unknown admin account — deliberately the
    same generic message/code for both (no "email exists but wrong
    password" oracle)."""

    status_code = 401
    code = "ADMIN_AUTH_ERROR"


class AdminAccountLockedError(AppError):
    status_code = 429
    code = "ADMIN_ACCOUNT_LOCKED"


class AdminAccountBlockedError(AppError):
    status_code = 403
    code = "ADMIN_ACCOUNT_BLOCKED"


class AdminLoginRateLimitError(AppError):
    status_code = 429
    code = "ADMIN_LOGIN_RATE_LIMIT"


class AdminUserNotFoundError(AppError):
    status_code = 404
    code = "ADMIN_USER_NOT_FOUND"


class DuplicateAdminEmailError(AppError):
    status_code = 409
    code = "DUPLICATE_ADMIN_EMAIL"


class AdminRoleNotFoundError(AppError):
    status_code = 404
    code = "ADMIN_ROLE_NOT_FOUND"


class InsufficientPermissionError(AppError):
    status_code = 403
    code = "INSUFFICIENT_PERMISSION"


class UserNotFoundError(AppError):
    """Generic admin user lookup (`/admin/users/{id}`) — distinct from the
    per-role SellerNotFoundError/BuyerNotFoundError/DriverNotFoundError,
    which look up the role-specific profile row, not the base `users` row."""

    status_code = 404
    code = "USER_NOT_FOUND"


class CategoryInUseError(AppError):
    """A category with products (or child categories) attached can't be
    deleted outright — mirrors the product soft-delete precedent (Phase 6
    spec §11) rather than orphaning rows."""

    status_code = 400
    code = "CATEGORY_IN_USE"


class InvalidCategoryParentError(AppError):
    """A category can't be its own parent, or its own descendant's parent
    (would create a cycle)."""

    status_code = 400
    code = "INVALID_CATEGORY_PARENT"


class SupportTicketNotFoundError(AppError):
    status_code = 404
    code = "SUPPORT_TICKET_NOT_FOUND"


class SettingNotFoundError(AppError):
    status_code = 404
    code = "SETTING_NOT_FOUND"


class InvalidSettingValueError(AppError):
    status_code = 400
    code = "INVALID_SETTING_VALUE"


class FeatureFlagNotFoundError(AppError):
    status_code = 404
    code = "FEATURE_FLAG_NOT_FOUND"


class FarmerDocumentNotFoundError(AppError):
    status_code = 404
    code = "FARMER_DOCUMENT_NOT_FOUND"


class ReportExportNotFoundError(AppError):
    status_code = 404
    code = "REPORT_EXPORT_NOT_FOUND"


class BackgroundJobNotFoundError(AppError):
    status_code = 404
    code = "BACKGROUND_JOB_NOT_FOUND"


class OutboxEventNotFoundError(AppError):
    status_code = 404
    code = "OUTBOX_EVENT_NOT_FOUND"


class DriverReassignmentNotPossibleError(AppError):
    """No delivery to reassign away from (already DELIVERED/CANCELLED), or
    no other driver currently available to search for."""

    status_code = 400
    code = "DRIVER_REASSIGNMENT_NOT_POSSIBLE"


# --- Phase 12: marketplace, search, cart & checkout engine ------------------


class OrderItemNotFoundError(AppError):
    status_code = 404
    code = "ORDER_ITEM_NOT_FOUND"


class ReviewNotFoundError(AppError):
    status_code = 404
    code = "REVIEW_NOT_FOUND"


class DuplicateReviewError(AppError):
    """One review per order item (spec §15) — a second attempt on the same
    item is rejected rather than silently overwritten."""

    status_code = 409
    code = "DUPLICATE_REVIEW"


class ReviewNotAllowedError(AppError):
    """The order isn't COMPLETED yet, or the item doesn't belong to this
    buyer's order (spec §14)."""

    status_code = 400
    code = "REVIEW_NOT_ALLOWED"


class InvalidPickupCodeError(AppError):
    status_code = 400
    code = "INVALID_PICKUP_CODE"


class PickupCodeAttemptsExceededError(AppError):
    status_code = 429
    code = "PICKUP_CODE_ATTEMPTS_EXCEEDED"


class PickupCodeNotIssuedError(AppError):
    """The order has no pickup code yet (wrong delivery method, or not
    READY_FOR_PICKUP yet)."""

    status_code = 400
    code = "PICKUP_CODE_NOT_ISSUED"


class StockAlertNotFoundError(AppError):
    status_code = 404
    code = "STOCK_ALERT_NOT_FOUND"


class SearchHistoryNotFoundError(AppError):
    status_code = 404
    code = "SEARCH_HISTORY_NOT_FOUND"


# --- Phase 13: driver marketplace & smart dispatch engine -------------------


class ChatNotAllowedError(AppError):
    """Not a participant of this delivery, or the delivery has ended and
    chat is now read-only (spec §59)."""

    status_code = 403
    code = "CHAT_NOT_ALLOWED"


class DriverOfferRateLimitError(AppError):
    status_code = 429
    code = "DRIVER_OFFER_RATE_LIMIT"


class DeliverySearchNotFailedError(AppError):
    """Retry-search was requested but the delivery request isn't in FAILED
    (spec §67-68) — nothing to retry."""

    status_code = 400
    code = "DELIVERY_SEARCH_NOT_FAILED"


class ComplaintNotFoundError(AppError):
    status_code = 404
    code = "COMPLAINT_NOT_FOUND"


# --- Phase 14: communication, chat, notifications & support -----------------


class ConversationNotFoundError(AppError):
    status_code = 404
    code = "CONVERSATION_NOT_FOUND"


class MessageNotFoundError(AppError):
    status_code = 404
    code = "MESSAGE_NOT_FOUND"


class MessageEditNotAllowedError(AppError):
    """Not the sender, message type isn't TEXT, or the edit window
    (MESSAGE_EDIT_WINDOW_SECONDS) has passed (spec §20)."""

    status_code = 403
    code = "MESSAGE_EDIT_NOT_ALLOWED"


class ConversationClosedError(AppError):
    """Conversation is READ_ONLY/CLOSED — no new messages accepted (spec
    §15)."""

    status_code = 400
    code = "CONVERSATION_CLOSED"


class UserBlockedError(AppError):
    """Sender is blocked by the recipient (or vice versa) and there is no
    active order/delivery overriding the block (spec §23)."""

    status_code = 403
    code = "USER_BLOCKED"


class DuplicateMessageError(AppError):
    """Same `(conversation_id, client_message_id)` seen before — the
    idempotent retried-send case (spec §104) is handled by returning the
    original message, not raising; this is reserved for a genuinely
    inconsistent client_message_id reuse across two different requests
    that must fail loudly."""

    status_code = 409
    code = "DUPLICATE_MESSAGE"


class AttachmentNotFoundError(AppError):
    status_code = 404
    code = "ATTACHMENT_NOT_FOUND"


class AttachmentTooLargeError(AppError):
    status_code = 400
    code = "ATTACHMENT_TOO_LARGE"


class InvalidAttachmentTypeError(AppError):
    status_code = 400
    code = "INVALID_ATTACHMENT_TYPE"


class InvalidAttachmentSignatureError(AppError):
    """Signed attachment URL's HMAC/expiry doesn't check out (spec §19)."""

    status_code = 403
    code = "INVALID_ATTACHMENT_SIGNATURE"


class MessageReportNotFoundError(AppError):
    status_code = 404
    code = "MESSAGE_REPORT_NOT_FOUND"


class CannotBlockSelfError(AppError):
    status_code = 400
    code = "CANNOT_BLOCK_SELF"


class MessageRateLimitError(AppError):
    status_code = 429
    code = "MESSAGE_RATE_LIMIT"


class UnsafeContentError(AppError):
    """Message content contains a disallowed URL scheme
    (javascript:/data:) — spec §83."""

    status_code = 400
    code = "UNSAFE_CONTENT"


class CriticalNotificationTypeError(AppError):
    """A user tried to disable a notification type they're not allowed to
    (spec §31 — PAYMENT_SUCCESS/PAYMENT_FAILED/REFUND_COMPLETED/
    SECURITY_ALERT)."""

    status_code = 400
    code = "CRITICAL_NOTIFICATION_TYPE"


class TemplateNotFoundError(AppError):
    status_code = 404
    code = "TEMPLATE_NOT_FOUND"


class AnnouncementNotFoundError(AppError):
    status_code = 404
    code = "ANNOUNCEMENT_NOT_FOUND"


class SessionNotFoundError(AppError):
    status_code = 404
    code = "SESSION_NOT_FOUND"


class InvalidEmailTokenError(AppError):
    status_code = 400
    code = "INVALID_EMAIL_TOKEN"


class EmailTokenExpiredError(AppError):
    status_code = 400
    code = "EMAIL_TOKEN_EXPIRED"


class DuplicateEmailError(AppError):
    status_code = 409
    code = "DUPLICATE_EMAIL"


class DuplicatePhoneError(AppError):
    status_code = 409
    code = "DUPLICATE_PHONE"


class PasswordResetRateLimitError(AppError):
    status_code = 429
    code = "PASSWORD_RESET_RATE_LIMIT"


# -- Phase 15: Analytics, BI & Business Intelligence -------------------


class RegionNotFoundError(AppError):
    status_code = 404
    code = "REGION_NOT_FOUND"


class AlertRuleNotFoundError(AppError):
    status_code = 404
    code = "ALERT_RULE_NOT_FOUND"


class ScheduledReportNotFoundError(AppError):
    status_code = 404
    code = "SCHEDULED_REPORT_NOT_FOUND"


class InvalidDateRangeError(AppError):
    status_code = 400
    code = "INVALID_DATE_RANGE"


class ExportTooLargeError(AppError):
    status_code = 400
    code = "EXPORT_TOO_LARGE"


# -- Phase 16: Smart Dispatch & Dynamic Pricing Engine -------------------


class PriceFrozenError(AppError):
    status_code = 409
    code = "PRICE_FROZEN"


class PricingRuleNotFoundError(AppError):
    status_code = 404
    code = "PRICING_RULE_NOT_FOUND"


class SurgeRuleNotFoundError(AppError):
    status_code = 404
    code = "SURGE_RULE_NOT_FOUND"


class SmartDispatchDisabledError(AppError):
    status_code = 409
    code = "SMART_DISPATCH_DISABLED"


# -- Phase 17: Marketplace, Product Discovery & B2B Ordering Engine ------


class RfqNotFoundError(AppError):
    status_code = 404
    code = "RFQ_NOT_FOUND"


class RfqNotRespondableError(AppError):
    status_code = 409
    code = "RFQ_NOT_RESPONDABLE"


class QuoteNotFoundError(AppError):
    status_code = 404
    code = "QUOTE_NOT_FOUND"


class QuoteNotRespondableError(AppError):
    status_code = 409
    code = "QUOTE_NOT_RESPONDABLE"


class InvoiceNotFoundError(AppError):
    status_code = 404
    code = "INVOICE_NOT_FOUND"


class RecurringOrderNotFoundError(AppError):
    status_code = 404
    code = "RECURRING_ORDER_NOT_FOUND"


class BulkImportJobNotFoundError(AppError):
    status_code = 404
    code = "BULK_IMPORT_JOB_NOT_FOUND"


class BulkImportTooLargeError(AppError):
    status_code = 400
    code = "BULK_IMPORT_TOO_LARGE"


class ProductReportNotFoundError(AppError):
    status_code = 404
    code = "PRODUCT_REPORT_NOT_FOUND"


# -- Phase 18: Payment, Wallet, Escrow & Financial System -------------------


class EscrowNotFoundError(AppError):
    status_code = 404
    code = "ESCROW_NOT_FOUND"


class EscrowNotReleasableError(AppError):
    status_code = 409
    code = "ESCROW_NOT_RELEASABLE"


class DisputeNotFoundError(AppError):
    status_code = 404
    code = "DISPUTE_NOT_FOUND"


class DisputeAlreadyResolvedError(AppError):
    status_code = 409
    code = "DISPUTE_ALREADY_RESOLVED"


class DisputeAlreadyOpenError(AppError):
    status_code = 409
    code = "DISPUTE_ALREADY_OPEN"


class DisputeRefundFailedError(AppError):
    status_code = 502
    code = "DISPUTE_REFUND_FAILED"


class CommissionRuleNotFoundError(AppError):
    status_code = 404
    code = "COMMISSION_RULE_NOT_FOUND"


class PayoutAmountTooHighError(AppError):
    status_code = 400
    code = "PAYOUT_AMOUNT_TOO_HIGH"


class PayoutNotRetryableError(AppError):
    status_code = 409
    code = "PAYOUT_NOT_RETRYABLE"


class PayoutRetryLimitExceededError(AppError):
    status_code = 409
    code = "PAYOUT_RETRY_LIMIT_EXCEEDED"


# --- Phase 19: admin panel, analytics, AI & platform intelligence ----------


class RejectionReasonRequiredError(AppError):
    status_code = 400
    code = "REJECTION_REASON_REQUIRED"


class ReassignReasonRequiredError(AppError):
    status_code = 400
    code = "REASSIGN_REASON_REQUIRED"


class DocumentNotFoundError(AppError):
    status_code = 404
    code = "DOCUMENT_NOT_FOUND"


class DocumentAlreadyReviewedError(AppError):
    status_code = 409
    code = "DOCUMENT_ALREADY_REVIEWED"


class BuyerVerificationNotPossibleError(AppError):
    status_code = 409
    code = "BUYER_VERIFICATION_NOT_POSSIBLE"


class RiskScoreNotFoundError(AppError):
    status_code = 404
    code = "RISK_SCORE_NOT_FOUND"


class MfaAlreadyEnabledError(AppError):
    status_code = 409
    code = "MFA_ALREADY_ENABLED"


class MfaNotEnabledError(AppError):
    status_code = 409
    code = "MFA_NOT_ENABLED"


class MfaNotPendingError(AppError):
    status_code = 409
    code = "MFA_NOT_PENDING"


class InvalidMfaCodeError(AppError):
    status_code = 400
    code = "INVALID_MFA_CODE"


class MfaCodeRequiredError(AppError):
    status_code = 401
    code = "MFA_CODE_REQUIRED"


class DataRequestAlreadyPendingError(AppError):
    status_code = 409
    code = "DATA_REQUEST_ALREADY_PENDING"


class DataRequestNotFoundError(AppError):
    status_code = 404
    code = "DATA_REQUEST_NOT_FOUND"


class DataRequestAlreadyProcessedError(AppError):
    status_code = 409
    code = "DATA_REQUEST_ALREADY_PROCESSED"


class ExperimentNotFoundError(AppError):
    status_code = 404
    code = "EXPERIMENT_NOT_FOUND"


class ExperimentKeyExistsError(AppError):
    status_code = 409
    code = "EXPERIMENT_KEY_EXISTS"


class AiRateLimitError(AppError):
    status_code = 429
    code = "AI_RATE_LIMIT"


class AiQueryNotUnderstoodError(AppError):
    status_code = 400
    code = "AI_QUERY_NOT_UNDERSTOOD"


# --- Phase 20: production, security, deployment, QA & launch ----------------


class SearchRateLimitError(AppError):
    status_code = 429
    code = "RATE_LIMITED"


class WebhookRateLimitError(AppError):
    status_code = 429
    code = "RATE_LIMITED"


class WeakPasswordError(AppError):
    status_code = 400
    code = "WEAK_PASSWORD"
