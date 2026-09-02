"""All Postgres-native enum types used across the schema.

Kept in one module so a value used by more than one table (e.g. VerificationStatus
for both farmers and drivers) is defined once instead of duplicated per model.
"""

import enum


class UserRole(str, enum.Enum):
    # FARMER is kept, but retired from selection/authorization (Phase 23:
    # farmer -> seller domain migration) — every persisted FARMER row was
    # migrated to SELLER, and new signups can only pick SELLER. The value
    # stays defined (a) because Postgres enums can't drop values without a
    # full type-swap migration, and (b) it's still a valid historical value
    # for old audit/analytics rows that recorded "FARMER" at the time.
    FARMER = "FARMER"
    SELLER = "SELLER"
    BUYER = "BUYER"
    DRIVER = "DRIVER"
    ADMIN = "ADMIN"


class VerificationStatus(str, enum.Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


class FarmerStatus(str, enum.Enum):
    ACTIVE = "ACTIVE"
    SUSPENDED = "SUSPENDED"


class BuyerStatus(str, enum.Enum):
    ACTIVE = "ACTIVE"
    SUSPENDED = "SUSPENDED"


class BusinessType(str, enum.Enum):
    RESTAURANT = "RESTAURANT"
    SHOP = "SHOP"
    SUPERMARKET = "SUPERMARKET"
    CAFE = "CAFE"
    HOTEL = "HOTEL"
    CANTEEN = "CANTEEN"
    OTHER = "OTHER"


class DriverStatus(str, enum.Enum):
    OFFLINE = "OFFLINE"
    AVAILABLE = "AVAILABLE"
    BUSY = "BUSY"
    ON_DELIVERY = "ON_DELIVERY"


class VehicleType(str, enum.Enum):
    CAR = "CAR"
    MINIVAN = "MINIVAN"
    VAN = "VAN"
    TRUCK = "TRUCK"
    REFRIGERATED_TRUCK = "REFRIGERATED_TRUCK"
    OTHER = "OTHER"


class VehicleDocumentType(str, enum.Enum):
    TECH_PASSPORT = "TECH_PASSPORT"
    INSURANCE = "INSURANCE"
    OTHER = "OTHER"


class DocumentStatus(str, enum.Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    EXPIRED = "EXPIRED"


class ProductUnit(str, enum.Enum):
    KG = "KG"
    TON = "TON"
    LITER = "LITER"
    PIECE = "PIECE"
    BOX = "BOX"
    # Phase 17 spec §6 additions — additive, no existing row's unit changes.
    BAG = "BAG"
    CRATE = "CRATE"


class ProductStatus(str, enum.Enum):
    DRAFT = "DRAFT"
    ACTIVE = "ACTIVE"
    OUT_OF_STOCK = "OUT_OF_STOCK"
    INACTIVE = "INACTIVE"


class DeliveryMethod(str, enum.Enum):
    PICKUP = "PICKUP"
    FARMER_DELIVERY = "FARMER_DELIVERY"
    AGROSOTIB_DRIVER = "AGROSOTIB_DRIVER"


class OrderStatus(str, enum.Enum):
    PENDING = "PENDING"
    CONFIRMED = "CONFIRMED"
    FARMER_ACCEPTED = "FARMER_ACCEPTED"
    PREPARING = "PREPARING"
    READY_FOR_PICKUP = "READY_FOR_PICKUP"
    DRIVER_SEARCHING = "DRIVER_SEARCHING"
    DRIVER_ASSIGNED = "DRIVER_ASSIGNED"
    DRIVER_ARRIVED = "DRIVER_ARRIVED"
    PICKED_UP = "PICKED_UP"
    IN_TRANSIT = "IN_TRANSIT"
    DELIVERED = "DELIVERED"
    CANCELLED = "CANCELLED"
    COMPLETED = "COMPLETED"


class OrderGroupStatus(str, enum.Enum):
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    PARTIALLY_COMPLETED = "PARTIALLY_COMPLETED"
    CANCELLED = "CANCELLED"


class CancellationReason(str, enum.Enum):
    """Covers both buyer cancellation (Phase 7 spec §23) and farmer rejection
    (spec §18) reasons in one type — a rejected order is cancelled from the
    order's point of view either way, and keeping one enum avoids a
    duplicate OTHER/PRODUCT_UNAVAILABLE pair."""

    CUSTOMER_CHANGED_MIND = "CUSTOMER_CHANGED_MIND"
    FARMER_REQUEST = "FARMER_REQUEST"
    PRODUCT_UNAVAILABLE = "PRODUCT_UNAVAILABLE"
    DELIVERY_PROBLEM = "DELIVERY_PROBLEM"
    PAYMENT_FAILED = "PAYMENT_FAILED"
    TOO_LARGE = "TOO_LARGE"
    FARMER_BUSY = "FARMER_BUSY"
    PRICE_ERROR = "PRICE_ERROR"
    OTHER = "OTHER"


class DeliveryRequestStatus(str, enum.Enum):
    # Spec §3/§112 also names REQUESTED, SEARCHING_DRIVER, DRIVER_ASSIGNED,
    # DRIVER_ARRIVING — none of those are added as distinct values here.
    # REQUESTED/SEARCHING_DRIVER are the same instant as SEARCHING (a
    # request is created already-searching, spec §8 — there's no
    # observable gap to name separately); ASSIGNED already *is*
    # DRIVER_ASSIGNED (naming difference only, Phase 8); DRIVER_ARRIVING
    # has no distinct trigger in this codebase (nothing currently detects
    # "en route" as separate from "assigned but not yet arrived") — adding
    # it would be a value with no producing code path, the
    # `DriverStatus.ON_DELIVERY` non-precedent this project avoids.
    # Renaming ASSIGNED itself was also rejected — a value used this
    # pervasively (driver_offer_service.py, delivery_service.py,
    # driver_matching_service.py, admin code) isn't worth the migration
    # risk for a same-meaning rename. See docs/database.md §19.1.
    SEARCHING = "SEARCHING"
    # Spec §3's OFFER_SENT, by contrast, *is* genuinely new and additive
    # (Phase 16 spec §60/§63) — while a batch of DriverOffers is
    # outstanding, the request is here instead of SEARCHING, so the admin
    # dispatch dashboard can distinguish "no offers out yet / between
    # rounds" from "waiting on a driver to respond." Set by
    # `DriverMatchingService.find_and_offer()`, cleared back to SEARCHING
    # when a batch is exhausted with no acceptance.
    OFFER_SENT = "OFFER_SENT"
    ASSIGNED = "ASSIGNED"
    DRIVER_ARRIVED = "DRIVER_ARRIVED"
    PICKED_UP = "PICKED_UP"
    IN_TRANSIT = "IN_TRANSIT"
    DELIVERED = "DELIVERED"
    CANCELLED = "CANCELLED"
    # Phase 13 spec §67-68 — a request whose search permanently exhausted
    # every radius/attempt with no driver found. Deliberately terminal and
    # distinct from CANCELLED (nobody chose to stop it, dispatch simply
    # couldn't find anyone) — `release_stale_delivery_job` sets this.
    FAILED = "FAILED"


class DriverOfferStatus(str, enum.Enum):
    SENT = "SENT"
    ACCEPTED = "ACCEPTED"
    REJECTED = "REJECTED"
    EXPIRED = "EXPIRED"
    CANCELLED = "CANCELLED"


class DriverCancellationReason(str, enum.Enum):
    VEHICLE_PROBLEM = "VEHICLE_PROBLEM"
    EMERGENCY = "EMERGENCY"
    WRONG_CARGO = "WRONG_CARGO"
    CUSTOMER_UNAVAILABLE = "CUSTOMER_UNAVAILABLE"
    OTHER = "OTHER"


class RejectionReason(str, enum.Enum):
    # LOW_PRICE (not spec §31's PRICE_LOW) and DriverOfferStatus.SENT (not
    # spec §24's PENDING) are both kept — naming-only differences on an
    # already-live, exercised enum aren't worth a migration. WRONG_VEHICLE
    # is the one genuinely new value (spec §31) — HEAVY_CARGO/WRONG_ROUTE
    # stay as this project's existing extra nuance beyond the spec's
    # minimal 5-reason list.
    LOW_PRICE = "LOW_PRICE"
    TOO_FAR = "TOO_FAR"
    HEAVY_CARGO = "HEAVY_CARGO"
    BUSY = "BUSY"
    WRONG_ROUTE = "WRONG_ROUTE"
    WRONG_VEHICLE = "WRONG_VEHICLE"
    OTHER = "OTHER"


class AssignmentType(str, enum.Enum):
    """How a DriverAssignment came to exist (Phase 13 spec §39-40) — a
    label for analytics/audit, not something dispatch logic branches on.
    AUTO_DISPATCH has no producing code path in this codebase yet (there is
    no force-assign-without-offer flow) — kept as a documented, reserved
    value, same precedent as DriverStatus.ON_DELIVERY."""

    AUTO_DISPATCH = "AUTO_DISPATCH"
    DRIVER_ACCEPT = "DRIVER_ACCEPT"
    ADMIN_ASSIGN = "ADMIN_ASSIGN"
    REASSIGNMENT = "REASSIGNMENT"


class PaymentStatus(str, enum.Enum):
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    PAID = "PAID"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    REFUND_PENDING = "REFUND_PENDING"
    REFUNDED = "REFUNDED"
    PARTIALLY_REFUNDED = "PARTIALLY_REFUNDED"


class PaymentProviderName(str, enum.Enum):
    MOCK = "MOCK"
    OTHER = "OTHER"


class PaymentMethod(str, enum.Enum):
    """MVP only ever sets MOCK; the rest are the architecture seam a real
    provider integration selects from (Phase 10 spec §6)."""

    MOCK = "MOCK"
    CARD = "CARD"
    BANK_CARD = "BANK_CARD"
    ONLINE = "ONLINE"
    CASH = "CASH"
    OTHER = "OTHER"


class TransactionType(str, enum.Enum):
    """Phase 7-9's simple per-user ledger (`transactions` table) — superseded
    by `LedgerTransactionType`/`financial_transactions` as of Phase 10 (see
    that model's docstring), kept only for historical rows already written
    and the dashboards that still read them.
    """

    BUYER_PAYMENT = "BUYER_PAYMENT"
    FARMER_PAYOUT = "FARMER_PAYOUT"
    DRIVER_PAYOUT = "DRIVER_PAYOUT"
    PLATFORM_COMMISSION = "PLATFORM_COMMISSION"
    REFUND = "REFUND"


class LedgerTransactionType(str, enum.Enum):
    """Phase 10 spec §19 — the double-entry financial ledger's transaction
    types (`financial_transactions.type`)."""

    BUYER_PAYMENT = "BUYER_PAYMENT"
    FARMER_EARNING = "FARMER_EARNING"
    DRIVER_EARNING = "DRIVER_EARNING"
    PLATFORM_COMMISSION = "PLATFORM_COMMISSION"
    DELIVERY_FEE = "DELIVERY_FEE"
    REFUND = "REFUND"
    PAYOUT = "PAYOUT"
    ADJUSTMENT = "ADJUSTMENT"


class LedgerEntryStatus(str, enum.Enum):
    """A `financial_transactions` row is POSTED the instant it's written
    (spec §21 — never updated in place) and stays that way forever; REVERSED
    just flags that a later, separate reversal row has since offset it, for
    query convenience — the row's own amount/accounts never change."""

    POSTED = "POSTED"
    REVERSED = "REVERSED"


class WalletOwnerType(str, enum.Enum):
    FARMER = "FARMER"
    DRIVER = "DRIVER"
    PLATFORM = "PLATFORM"
    # Phase 18 spec §20-21, §64 — a buyer wallet exists for symmetry/display
    # (`GET /wallet`) and as the seam a future store-credit/buyer-refund-
    # to-wallet flow would use; nothing credits it yet in this phase (a
    # refund still always goes back through the payment provider, spec's
    # own established Phase 10 flow, left unchanged).
    BUYER = "BUYER"


class WalletBalanceField(str, enum.Enum):
    AVAILABLE = "AVAILABLE"
    PENDING = "PENDING"


class PayoutStatus(str, enum.Enum):
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class RefundType(str, enum.Enum):
    FULL_REFUND = "FULL_REFUND"
    PARTIAL_REFUND = "PARTIAL_REFUND"


class RefundReason(str, enum.Enum):
    PRODUCT_UNAVAILABLE = "PRODUCT_UNAVAILABLE"
    DAMAGED_PRODUCT = "DAMAGED_PRODUCT"
    WRONG_PRODUCT = "WRONG_PRODUCT"
    DELIVERY_FAILURE = "DELIVERY_FAILURE"
    BUYER_REQUEST = "BUYER_REQUEST"
    FARMER_REQUEST = "FARMER_REQUEST"
    ADMIN_ADJUSTMENT = "ADMIN_ADJUSTMENT"
    OTHER = "OTHER"


class RefundStatus(str, enum.Enum):
    REFUND_PENDING = "REFUND_PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    PROCESSING = "PROCESSING"
    REFUNDED = "REFUNDED"
    FAILED = "FAILED"


class NotificationType(str, enum.Enum):
    ORDER_CREATED = "ORDER_CREATED"
    ORDER_CONFIRMED = "ORDER_CONFIRMED"
    ORDER_CANCELLED = "ORDER_CANCELLED"
    ORDER_READY = "ORDER_READY"
    ORDER_COMPLETED = "ORDER_COMPLETED"
    NEW_ORDER = "NEW_ORDER"
    FARMER_ACCEPTED = "FARMER_ACCEPTED"
    DRIVER_SEARCHING = "DRIVER_SEARCHING"
    DRIVER_ASSIGNED = "DRIVER_ASSIGNED"
    DRIVER_ARRIVED = "DRIVER_ARRIVED"
    ORDER_PICKED_UP = "ORDER_PICKED_UP"
    ORDER_IN_TRANSIT = "ORDER_IN_TRANSIT"
    ORDER_DELIVERED = "ORDER_DELIVERED"
    PAYMENT_COMPLETED = "PAYMENT_COMPLETED"
    PAYMENT_SUCCESS = "PAYMENT_SUCCESS"
    PAYMENT_FAILED = "PAYMENT_FAILED"
    NEW_DRIVER_JOB = "NEW_DRIVER_JOB"
    JOB_CANCELLED = "JOB_CANCELLED"
    JOB_UPDATED = "JOB_UPDATED"
    DELIVERY_REMINDER = "DELIVERY_REMINDER"
    DELIVERY_DELAY_WARNING = "DELIVERY_DELAY_WARNING"
    REFUND_REQUESTED = "REFUND_REQUESTED"
    REFUND_COMPLETED = "REFUND_COMPLETED"
    REFUND_FAILED = "REFUND_FAILED"
    EARNING_CREATED = "EARNING_CREATED"
    PAYOUT_CREATED = "PAYOUT_CREATED"
    PAYOUT_COMPLETED = "PAYOUT_COMPLETED"
    PAYOUT_FAILED = "PAYOUT_FAILED"
    SUPPORT_REPLY = "SUPPORT_REPLY"
    SYSTEM_ALERT = "SYSTEM_ALERT"
    PRODUCT_BACK_IN_STOCK = "PRODUCT_BACK_IN_STOCK"
    NEW_CHAT_MESSAGE = "NEW_CHAT_MESSAGE"
    NO_DRIVER_AVAILABLE = "NO_DRIVER_AVAILABLE"
    # Phase 14 spec §28, §75 — a security-relevant account event (new-device
    # login, phone/password changed). Deliberately distinct from the
    # existing generic SYSTEM_ALERT/SUPPORT_REPLY: this is the one type a
    # user is never allowed to fully silence (spec §31).
    SECURITY_ALERT = "SECURITY_ALERT"
    # Phase 14 spec §66-68 — an admin-authored platform-wide announcement,
    # distinct from SYSTEM_ALERT (which is an automated/operational notice,
    # e.g. maintenance mode toggling — Phase 11 spec §58).
    SYSTEM_ANNOUNCEMENT = "SYSTEM_ANNOUNCEMENT"
    # Phase 17 spec §84-88 — RFQ/Quote negotiation flow.
    RFQ_RECEIVED = "RFQ_RECEIVED"
    QUOTE_RECEIVED = "QUOTE_RECEIVED"
    QUOTE_ACCEPTED = "QUOTE_ACCEPTED"
    # Phase 18 spec §57-61 — payment dispute flow.
    DISPUTE_OPENED = "DISPUTE_OPENED"
    DISPUTE_RESOLVED = "DISPUTE_RESOLVED"


class StockReservationStatus(str, enum.Enum):
    """Order-item-level stock hold (Phase 12 spec §36-38) — AVAILABLE (not
    modeled here, it's just Product.available_quantity) -> RESERVED (order
    created, quantity already decremented) -> SOLD (payment succeeded) or
    RELEASED (payment never came within STOCK_RESERVATION_MINUTES, worker
    puts the quantity back)."""

    RESERVED = "RESERVED"
    RELEASED = "RELEASED"
    SOLD = "SOLD"


class ComplaintStatus(str, enum.Enum):
    OPEN = "OPEN"
    IN_REVIEW = "IN_REVIEW"
    RESOLVED = "RESOLVED"
    REJECTED = "REJECTED"


class ComplaintCategory(str, enum.Enum):
    """Phase 13 spec §57 — typed categories for a buyer's complaint about a
    driver, alongside the free-text `reason` the model already had."""

    LATE = "LATE"
    RUDE_BEHAVIOR = "RUDE_BEHAVIOR"
    DAMAGE = "DAMAGE"
    WRONG_DELIVERY = "WRONG_DELIVERY"
    OTHER = "OTHER"


class OutboxStatus(str, enum.Enum):
    """Outbox pattern delivery state (Phase 9 spec §6-9)."""

    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    PROCESSED = "PROCESSED"
    FAILED = "FAILED"


class DevicePlatform(str, enum.Enum):
    WEB = "WEB"
    ANDROID = "ANDROID"
    IOS = "IOS"


class NotificationChannel(str, enum.Enum):
    """A user's per-channel opt-in (Phase 9 spec §27-28)."""

    IN_APP = "IN_APP"
    PUSH = "PUSH"
    SMS = "SMS"
    EMAIL = "EMAIL"
    TELEGRAM = "TELEGRAM"


class NotificationPriority(str, enum.Enum):
    """Not persisted on its own column — derived per NotificationType by
    `notification_service.PRIORITY_BY_TYPE` (spec §34) and used to decide
    provider fan-out ordering / future push urgency flags."""

    LOW = "LOW"
    NORMAL = "NORMAL"
    HIGH = "HIGH"
    URGENT = "URGENT"


# --- Phase 11: admin panel, RBAC & platform management ---------------------


class AdminRoleName(str, enum.Enum):
    """The six fixed back-office roles (spec §2). `admin_roles` is still a
    real table (not just this enum) so `role_permissions` can be edited
    without a migration — but which six names may exist is fixed here."""

    SUPER_ADMIN = "SUPER_ADMIN"
    ADMIN = "ADMIN"
    MODERATOR = "MODERATOR"
    FINANCE_MANAGER = "FINANCE_MANAGER"
    LOGISTICS_MANAGER = "LOGISTICS_MANAGER"
    SUPPORT_MANAGER = "SUPPORT_MANAGER"


class AdminUserStatus(str, enum.Enum):
    ACTIVE = "ACTIVE"
    BLOCKED = "BLOCKED"


class UserAccountStatus(str, enum.Enum):
    """`/admin/users/{id}/status` (spec §9) — an account-wide status
    independent of the existing per-role FarmerStatus/BuyerStatus (still
    authoritative for role-specific gating, e.g. `require_active_buyer()`).
    This one drives `User.is_active` for every role including ADMIN."""

    ACTIVE = "ACTIVE"
    BLOCKED = "BLOCKED"
    SUSPENDED = "SUSPENDED"
    # Phase 19 spec §107 — self-service deactivation (DataRequestService),
    # distinct from an admin-imposed BLOCKED/SUSPENDED: reversible only by
    # the account holder logging back in (not an admin restriction).
    DEACTIVATED = "DEACTIVATED"


class DriverAdminStatus(str, enum.Enum):
    """Drivers had no ACTIVE/SUSPENDED admin-status column before Phase 11
    (only `verification_status` gated them) — mirrors FarmerStatus/
    BuyerStatus so admin suspension works the same way across all three
    seller-side roles without touching the `DriverStatus` operational state
    machine (OFFLINE/AVAILABLE/BUSY/ON_DELIVERY, which matching/offers key
    off directly)."""

    ACTIVE = "ACTIVE"
    SUSPENDED = "SUSPENDED"


class FarmerDocumentType(str, enum.Enum):
    ID = "ID"
    BUSINESS_DOCUMENT = "BUSINESS_DOCUMENT"
    FARM_CERTIFICATE = "FARM_CERTIFICATE"
    OTHER = "OTHER"


class ProductModerationStatus(str, enum.Enum):
    """Independent of `ProductStatus` (DRAFT/ACTIVE/OUT_OF_STOCK/INACTIVE,
    Phase 6 — farmer-controlled listing visibility). This is the admin
    content-moderation gate (spec §16-17); a product needs both
    `status == ACTIVE` and `moderation_status == APPROVED` to actually show
    in the marketplace. Defaults to APPROVED on existing/new rows so Phase
    6-10 behavior is unchanged until an admin actively moderates."""

    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    SUSPENDED = "SUSPENDED"
    ARCHIVED = "ARCHIVED"


class ProductRejectionReason(str, enum.Enum):
    INVALID_INFORMATION = "INVALID_INFORMATION"
    BAD_PHOTO = "BAD_PHOTO"
    WRONG_CATEGORY = "WRONG_CATEGORY"
    PROHIBITED_PRODUCT = "PROHIBITED_PRODUCT"
    DUPLICATE = "DUPLICATE"
    OTHER = "OTHER"


class SupportTicketCategory(str, enum.Enum):
    PAYMENT = "PAYMENT"
    ORDER = "ORDER"
    DELIVERY = "DELIVERY"
    PRODUCT = "PRODUCT"
    ACCOUNT = "ACCOUNT"
    DRIVER = "DRIVER"
    FARMER = "FARMER"
    OTHER = "OTHER"


class SupportTicketStatus(str, enum.Enum):
    OPEN = "OPEN"
    IN_PROGRESS = "IN_PROGRESS"
    WAITING_USER = "WAITING_USER"
    RESOLVED = "RESOLVED"
    CLOSED = "CLOSED"


class SupportTicketPriority(str, enum.Enum):
    LOW = "LOW"
    NORMAL = "NORMAL"
    HIGH = "HIGH"
    URGENT = "URGENT"


class SupportMessageSenderType(str, enum.Enum):
    USER = "USER"
    ADMIN = "ADMIN"


class SettingValueType(str, enum.Enum):
    STRING = "STRING"
    INTEGER = "INTEGER"
    DECIMAL = "DECIMAL"
    BOOLEAN = "BOOLEAN"
    JSON = "JSON"


class BackgroundJobStatus(str, enum.Enum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"


class ExportFormat(str, enum.Enum):
    CSV = "CSV"
    XLSX = "XLSX"
    PDF = "PDF"


class ExportStatus(str, enum.Enum):
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    READY = "READY"
    FAILED = "FAILED"


# --- Phase 14: communication, chat, notifications & support ----------------


class ConversationType(str, enum.Enum):
    """MVP conversations are always tied to an active order/delivery (spec
    §3) — a buyer/farmer/driver can't cold-message a stranger. SUPPORT is
    the one type not tied to an order at all."""

    BUYER_FARMER = "BUYER_FARMER"
    BUYER_DRIVER = "BUYER_DRIVER"
    FARMER_DRIVER = "FARMER_DRIVER"
    SUPPORT = "SUPPORT"


class ConversationStatus(str, enum.Enum):
    ACTIVE = "ACTIVE"
    READ_ONLY = "READ_ONLY"
    CLOSED = "CLOSED"


class ConversationParticipantRole(str, enum.Enum):
    BUYER = "BUYER"
    FARMER = "FARMER"
    DRIVER = "DRIVER"
    ADMIN = "ADMIN"


class MessageType(str, enum.Enum):
    TEXT = "TEXT"
    IMAGE = "IMAGE"
    FILE = "FILE"
    LOCATION = "LOCATION"
    SYSTEM = "SYSTEM"


class MessageReportReason(str, enum.Enum):
    SPAM = "SPAM"
    HARASSMENT = "HARASSMENT"
    FRAUD = "FRAUD"
    INAPPROPRIATE = "INAPPROPRIATE"
    OTHER = "OTHER"


class NotificationStatus(str, enum.Enum):
    """Per-row delivery state (spec §27) — distinct from `is_read`, which
    only ever meant "the in-app row was opened." PENDING is for a
    notification created by the scheduler/bulk path before it's actually
    been handed to any provider; everything created synchronously (the
    overwhelming majority of call sites, unchanged since Phase 7) goes
    straight to SENT."""

    PENDING = "PENDING"
    SENT = "SENT"
    DELIVERED = "DELIVERED"
    FAILED = "FAILED"
    READ = "READ"


class Language(str, enum.Enum):
    UZ = "UZ"
    RU = "RU"
    EN = "EN"


class AnnouncementTarget(str, enum.Enum):
    BUYERS = "BUYERS"
    FARMERS = "FARMERS"
    DRIVERS = "DRIVERS"
    ALL = "ALL"


class OtpUseCase(str, enum.Enum):
    """Namespaces the Redis OTP key (`otp:{use_case}:{phone}`) so two
    different flows for the same phone never collide (spec §38-41).
    PASSWORD_RESET and DELIVERY_CONFIRMATION are documented, reserved
    values with no producing code path in this codebase — password reset
    is token-based, not OTP-based (see `EmailTokenPurpose`), and delivery
    proof-of-delivery keeps Phase 8/13's existing, independently-tested
    hashed-code mechanism rather than being rewired onto this service.
    Same "reserved enum value, no live path" precedent as
    `DriverStatus.ON_DELIVERY`/`AssignmentType.AUTO_DISPATCH`."""

    LOGIN = "LOGIN"
    PHONE_VERIFICATION = "PHONE_VERIFICATION"
    PASSWORD_RESET = "PASSWORD_RESET"
    PHONE_CHANGE = "PHONE_CHANGE"
    DELIVERY_CONFIRMATION = "DELIVERY_CONFIRMATION"


class EmailTokenPurpose(str, enum.Enum):
    """One generic hashed-token table (`email_tokens`) serves both
    marketplace-user email verification and AdminUser password reset —
    same shape (random token, SHA-256 hash stored, expiry, single use),
    different `purpose` and exactly one of `user_id`/`admin_user_id` set,
    mirroring the existing `SupportTicketMessage.sender_user_id`/
    `sender_admin_id` idiom."""

    EMAIL_VERIFICATION = "EMAIL_VERIFICATION"
    PASSWORD_RESET = "PASSWORD_RESET"


# -- Phase 15: Analytics, BI & Business Intelligence -------------------


class AnalyticsEventType(str, enum.Enum):
    """The fixed event taxonomy analytics_events accepts (spec §2). Not
    every domain action needs to be here — only what downstream BI
    aggregation actually consumes; call sites that already have a
    perfectly good durable record (e.g. every `Order` row) don't need a
    parallel analytics event just to duplicate it."""

    USER_REGISTERED = "USER_REGISTERED"
    USER_LOGIN = "USER_LOGIN"
    USER_VERIFIED = "USER_VERIFIED"
    FARMER_REGISTERED = "FARMER_REGISTERED"
    DRIVER_REGISTERED = "DRIVER_REGISTERED"
    DRIVER_ONLINE = "DRIVER_ONLINE"
    DRIVER_OFFLINE = "DRIVER_OFFLINE"
    PRODUCT_CREATED = "PRODUCT_CREATED"
    PRODUCT_VIEWED = "PRODUCT_VIEWED"
    PRODUCT_UPDATED = "PRODUCT_UPDATED"
    ORDER_CREATED = "ORDER_CREATED"
    ORDER_CONFIRMED = "ORDER_CONFIRMED"
    ORDER_CANCELLED = "ORDER_CANCELLED"
    ORDER_COMPLETED = "ORDER_COMPLETED"
    DELIVERY_CREATED = "DELIVERY_CREATED"
    DRIVER_OFFER_SENT = "DRIVER_OFFER_SENT"
    DRIVER_OFFER_ACCEPTED = "DRIVER_OFFER_ACCEPTED"
    DRIVER_OFFER_REJECTED = "DRIVER_OFFER_REJECTED"
    DRIVER_ASSIGNED = "DRIVER_ASSIGNED"
    PICKUP_COMPLETED = "PICKUP_COMPLETED"
    DELIVERY_COMPLETED = "DELIVERY_COMPLETED"
    PAYMENT_SUCCESS = "PAYMENT_SUCCESS"
    PAYMENT_FAILED = "PAYMENT_FAILED"
    REFUND_CREATED = "REFUND_CREATED"
    REFUND_COMPLETED = "REFUND_COMPLETED"
    # Phase 19 (spec §39-51) — closes the product funnel's missing early
    # stage (VIEW -> CART -> ORDER_CREATED[=checkout] -> PAYMENT -> COMPLETED
    # in this codebase's architecture; see docs/business-logic.md §22 for why
    # spec's separate CHECKOUT stage collapses into ORDER_CREATED here).
    CART_CREATED = "CART_CREATED"


class AnalyticsActorType(str, enum.Enum):
    BUYER = "BUYER"
    FARMER = "FARMER"
    DRIVER = "DRIVER"
    ADMIN = "ADMIN"
    SYSTEM = "SYSTEM"


class AnalyticsEntityType(str, enum.Enum):
    USER = "USER"
    FARMER = "FARMER"
    DRIVER = "DRIVER"
    PRODUCT = "PRODUCT"
    ORDER = "ORDER"
    DELIVERY = "DELIVERY"
    DRIVER_OFFER = "DRIVER_OFFER"
    PAYMENT = "PAYMENT"
    REFUND = "REFUND"
    CART = "CART"


class NormalizedCancellationReason(str, enum.Enum):
    """A cross-cutting "who/what caused this" taxonomy (spec §11) computed
    on top of the existing `CancellationReason`/`DriverCancellationReason`
    enums — never stored as its own column (§18.x, `docs/database.md`).
    Order/DeliveryRequest keep their existing, more specific reason
    columns as the operational source of truth for *why*; this is purely
    a reporting-time bucket for *who/what*."""

    BUYER_CANCELLED = "BUYER_CANCELLED"
    FARMER_CANCELLED = "FARMER_CANCELLED"
    DRIVER_CANCELLED = "DRIVER_CANCELLED"
    NO_DRIVER = "NO_DRIVER"
    PAYMENT_FAILED = "PAYMENT_FAILED"
    SYSTEM_CANCELLED = "SYSTEM_CANCELLED"
    OTHER = "OTHER"


class PaymentFailureReason(str, enum.Enum):
    """A reporting-time bucket over `PaymentAttempt.error_code` (free text,
    Phase 10) — MockPaymentProvider doesn't emit a structured reason today
    and retrofitting it is out of scope, so `classify_payment_failure()`
    pattern-matches the existing free-text code into one of these."""

    INSUFFICIENT_FUNDS = "INSUFFICIENT_FUNDS"
    BANK_ERROR = "BANK_ERROR"
    TIMEOUT = "TIMEOUT"
    CANCELLED = "CANCELLED"
    PROVIDER_ERROR = "PROVIDER_ERROR"
    UNKNOWN = "UNKNOWN"


class AlertSeverity(str, enum.Enum):
    INFO = "INFO"
    WARNING = "WARNING"
    CRITICAL = "CRITICAL"


class AlertOperator(str, enum.Enum):
    GT = "GT"
    LT = "LT"
    GTE = "GTE"
    LTE = "LTE"
    EQ = "EQ"


class ReportFrequency(str, enum.Enum):
    DAILY = "DAILY"
    WEEKLY = "WEEKLY"
    MONTHLY = "MONTHLY"


# -- Phase 16: Smart Dispatch & Dynamic Pricing Engine ------------------


class GpsAnomalyType(str, enum.Enum):
    """MVP anomaly detection (spec §80) — deliberately simple heuristics,
    no ML/AI, per the spec's own scoping."""

    IMPOSSIBLE_SPEED = "IMPOSSIBLE_SPEED"
    LOCATION_JUMP = "LOCATION_JUMP"
    FAKE_STATIONARY = "FAKE_STATIONARY"
    OTHER = "OTHER"


# --- Phase 17: marketplace, product discovery & B2B ordering engine --------


class QualityGrade(str, enum.Enum):
    """Spec §54 — a configurable-looking but fixed MVP set; free-text quality
    claims in `description` cover anything finer-grained."""

    PREMIUM = "PREMIUM"
    A = "A"
    B = "B"
    STANDARD = "STANDARD"


class ProductReportReason(str, enum.Enum):
    """Spec §32 — buyer-initiated product report, distinct from `Complaint`
    (order-scoped) since a product can be reported before any order exists."""

    FAKE_PRODUCT = "FAKE_PRODUCT"
    WRONG_PRICE = "WRONG_PRICE"
    WRONG_DESCRIPTION = "WRONG_DESCRIPTION"
    LOW_QUALITY = "LOW_QUALITY"
    FRAUD = "FRAUD"
    OTHER = "OTHER"


class InventoryTransactionType(str, enum.Enum):
    """Spec §109 — a per-change audit row alongside the existing mutable
    `Product.available_quantity`; this is the "why did stock change" log,
    not a second source of truth (the column stays authoritative, this
    table is derived-and-append-only)."""

    SALE = "SALE"
    RESERVATION = "RESERVATION"
    RELEASE = "RELEASE"
    ADJUSTMENT = "ADJUSTMENT"
    RESTOCK = "RESTOCK"


class RfqStatus(str, enum.Enum):
    OPEN = "OPEN"
    QUOTED = "QUOTED"
    ACCEPTED = "ACCEPTED"
    CANCELLED = "CANCELLED"
    EXPIRED = "EXPIRED"


class QuoteStatus(str, enum.Enum):
    PENDING = "PENDING"
    ACCEPTED = "ACCEPTED"
    REJECTED = "REJECTED"
    EXPIRED = "EXPIRED"
    CANCELLED = "CANCELLED"


class RecurringOrderStatus(str, enum.Enum):
    """Spec §89-91 — architecture-only this phase (no scheduler wired to
    actually place orders yet); the table/status shape exists so a future
    phase can add the Celery job without a schema change."""

    ACTIVE = "ACTIVE"
    PAUSED = "PAUSED"
    CANCELLED = "CANCELLED"
    COMPLETED = "COMPLETED"


class RecurringOrderFrequency(str, enum.Enum):
    WEEKLY = "WEEKLY"
    MONTHLY = "MONTHLY"


class BulkImportStatus(str, enum.Enum):
    """Spec §64 — user-facing status for a farmer's CSV bulk-import job,
    distinct naming from the internal `BackgroundJobStatus` (PENDING/
    RUNNING/SUCCESS/FAILED) since this one is shown directly in the
    farmer's own UI, matching the spec's literal vocabulary."""

    QUEUED = "QUEUED"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


# --- Phase 18: payment, wallet, escrow & financial system -------------------


class EscrowStatus(str, enum.Enum):
    """Spec §29 — a real hold layer on top of the pre-existing pending/
    available wallet mechanic (Phase 10), not a replacement for it. HELD
    from payment success; RELEASE_PENDING once the order completes and
    `escrow_release_delay_hours` hasn't elapsed yet; RELEASED once the
    farmer's earning actually moves to available; DISPUTED blocks release
    entirely while a Dispute is open against this order."""

    HELD = "HELD"
    RELEASE_PENDING = "RELEASE_PENDING"
    RELEASED = "RELEASED"
    REFUNDED = "REFUNDED"
    PARTIALLY_REFUNDED = "PARTIALLY_REFUNDED"
    DISPUTED = "DISPUTED"


class DisputeStatus(str, enum.Enum):
    OPEN = "OPEN"
    UNDER_REVIEW = "UNDER_REVIEW"
    RESOLVED = "RESOLVED"
    REJECTED = "REJECTED"
    REFUNDED = "REFUNDED"
    PARTIALLY_REFUNDED = "PARTIALLY_REFUNDED"


class DisputeReason(str, enum.Enum):
    PRODUCT_NOT_RECEIVED = "PRODUCT_NOT_RECEIVED"
    PRODUCT_NOT_AS_DESCRIBED = "PRODUCT_NOT_AS_DESCRIBED"
    PAYMENT_CHARGED_INCORRECTLY = "PAYMENT_CHARGED_INCORRECTLY"
    UNAUTHORIZED_CHARGE = "UNAUTHORIZED_CHARGE"
    OTHER = "OTHER"


class DisputeResolutionAction(str, enum.Enum):
    """Spec §60 — the four admin actions a dispute review can end in."""

    FULL_REFUND = "FULL_REFUND"
    PARTIAL_REFUND = "PARTIAL_REFUND"
    RELEASE_FUNDS = "RELEASE_FUNDS"
    REJECT = "REJECT"


class RecipientType(str, enum.Enum):
    """Spec §33 — who a commission rule or payout leg applies to."""

    FARMER = "FARMER"
    DRIVER = "DRIVER"
    PLATFORM = "PLATFORM"


class PayoutMethod(str, enum.Enum):
    """Spec §70 — the destination *kind* a farmer/driver withdrawal targets.
    `Payout.destination` stays the free-text detail (account number, card
    PAN-masked reference) — this is just which bucket that detail belongs
    to, for filtering/display."""

    BANK_ACCOUNT = "BANK_ACCOUNT"
    CARD = "CARD"
    WALLET = "WALLET"
    OTHER = "OTHER"


# --- Phase 19: admin panel, analytics, AI & platform intelligence ----------


class RiskLevel(str, enum.Enum):
    """Spec §70 — banded from `RiskScore.score` (0-100): <25 LOW, <50
    MEDIUM, <75 HIGH, >=75 CRITICAL (`risk_scoring_service.py::_level_for`)."""

    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class RiskEntityType(str, enum.Enum):
    """What a `RiskScore` row is scoring — spec §67/§117 splits the admin
    surface into `/admin/risk/users` and `/admin/risk/orders`."""

    USER = "USER"
    ORDER = "ORDER"


class DataRequestType(str, enum.Enum):
    """Spec §106-107 — GDPR-style self-service requests."""

    EXPORT = "EXPORT"
    DELETION = "DELETION"


class DataRequestStatus(str, enum.Enum):
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    REJECTED = "REJECTED"


class ExperimentStatus(str, enum.Enum):
    """Spec §102-103 — A/B test lifecycle. Architecture only in this phase:
    no endpoint currently reads a live assignment to change behavior (see
    docs/business-logic.md §22 for the scoping note)."""

    DRAFT = "DRAFT"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    ARCHIVED = "ARCHIVED"
