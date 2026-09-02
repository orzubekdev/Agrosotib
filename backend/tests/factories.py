"""Small, explicit test-data builders — not a full factory framework, just
enough to keep the domain tests focused on the behaviour under test instead
of profile/address boilerplate."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from geoalchemy2.elements import WKTElement
from sqlalchemy.orm import Session

from app.core.passwords import hash_password
from app.models import (
    Address,
    AdminRole,
    AdminUser,
    AnalyticsAlertRule,
    AnalyticsEvent,
    Announcement,
    AuditLog,
    BackgroundJob,
    BuyerDailyMetric,
    BuyerProfile,
    Cart,
    CartItem,
    Complaint,
    Conversation,
    ConversationParticipant,
    DriverCooldown,
    DriverDailyMetric,
    DriverLocationHistory,
    DriverProfile,
    DriverSession,
    EmailToken,
    Farm,
    FarmerDailyMetric,
    FarmerDocument,
    FeatureFlag,
    FinancialAuditLog,
    FinancialTransaction,
    Message,
    MessageAttachment,
    MessageReport,
    MetricDefinition,
    Notification,
    NotificationPreference,
    NotificationTemplate,
    NotificationTypePreference,
    Order,
    OrderEvent,
    OrderGroup,
    OutboxEvent,
    Payment,
    PaymentAttempt,
    Payout,
    PlatformSetting,
    Product,
    ProductCategory,
    ProductDailyMetric,
    ProductReview,
    ProductStockAlert,
    Refund,
    Region,
    RegionDailyMetric,
    ReportExport,
    ScheduledReport,
    SearchHistory,
    SellerProfile,
    StockReservation,
    SupportTicket,
    SupportTicketNote,
    User,
    UserBlock,
    UserDevice,
    Wallet,
    WalletTransaction,
)
from app.models.delivery import DeliveryRequest, DriverAssignment, DriverOffer
from app.models.driver import Vehicle
from app.models.enums import (
    AdminRoleName,
    AdminUserStatus,
    AlertOperator,
    AlertSeverity,
    AnalyticsActorType,
    AnalyticsEntityType,
    AnalyticsEventType,
    AnnouncementTarget,
    BackgroundJobStatus,
    BusinessType,
    ComplaintCategory,
    ConversationParticipantRole,
    ConversationType,
    DeliveryMethod,
    DeliveryRequestStatus,
    DevicePlatform,
    DocumentStatus,
    DriverOfferStatus,
    DriverStatus,
    EmailTokenPurpose,
    ExportFormat,
    ExportStatus,
    FarmerDocumentType,
    Language,
    LedgerEntryStatus,
    LedgerTransactionType,
    MessageReportReason,
    MessageType,
    NotificationType,
    OutboxStatus,
    PaymentMethod,
    PaymentProviderName,
    PaymentStatus,
    PayoutStatus,
    ProductStatus,
    ProductUnit,
    RefundReason,
    RefundStatus,
    RefundType,
    ReportFrequency,
    SettingValueType,
    StockReservationStatus,
    SupportTicketCategory,
    SupportTicketPriority,
    SupportTicketStatus,
    UserRole,
    VehicleType,
    VerificationStatus,
    WalletBalanceField,
    WalletOwnerType,
)
from app.models.order import OrderItem


def unique_phone() -> str:
    return f"+99890{uuid.uuid4().int % 10_000_000:07d}"


def make_user(db: Session, role: UserRole, **kwargs) -> User:
    user = User(
        phone=kwargs.pop("phone", unique_phone()),
        full_name=kwargs.pop("full_name", "Test User"),
        role=role,
        **kwargs,
    )
    db.add(user)
    db.flush()
    return user


def make_farmer(db: Session, **kwargs) -> SellerProfile:
    user = make_user(db, UserRole.SELLER)
    farmer = SellerProfile(
        user_id=user.id, business_name=kwargs.pop("business_name", "Test Farm LLC"), **kwargs
    )
    db.add(farmer)
    db.flush()
    return farmer


def make_buyer(db: Session, **kwargs) -> BuyerProfile:
    user = make_user(db, UserRole.BUYER)
    buyer = BuyerProfile(
        user_id=user.id,
        company_name=kwargs.pop("company_name", "Test Restaurant"),
        business_type=kwargs.pop("business_type", BusinessType.RESTAURANT),
        **kwargs,
    )
    db.add(buyer)
    db.flush()
    return buyer


def make_driver(db: Session, **kwargs) -> DriverProfile:
    """Defaults match the model's own defaults (PENDING/OFFLINE) — pass
    verification_status=APPROVED, status=AVAILABLE explicitly for an
    eligible-for-matching driver (see make_available_driver below)."""
    user = make_user(db, UserRole.DRIVER)
    driver = DriverProfile(user_id=user.id, **kwargs)
    db.add(driver)
    db.flush()
    return driver


def make_available_driver(db: Session, **kwargs) -> DriverProfile:
    """A driver eligible for matching: APPROVED + AVAILABLE, with an active
    vehicle and a known location — the common setup Phase 8 matching/offer
    tests need."""
    driver = make_driver(
        db,
        verification_status=kwargs.pop("verification_status", VerificationStatus.APPROVED),
        status=kwargs.pop("status", DriverStatus.AVAILABLE),
        **kwargs,
    )
    set_driver_location(db, driver)
    make_vehicle(db, driver)
    return driver


def set_driver_location(
    db: Session, driver: DriverProfile, lat: float = 41.311081, lng: float = 69.240562
) -> DriverProfile:
    driver.current_location = WKTElement(f"POINT({lng} {lat})", srid=4326)
    driver.current_location_updated_at = datetime.now(UTC)
    db.flush()
    return driver


def make_vehicle(db: Session, driver: DriverProfile, **kwargs) -> Vehicle:
    vehicle = Vehicle(
        driver_id=driver.id,
        vehicle_type=kwargs.pop("vehicle_type", VehicleType.VAN),
        plate_number=kwargs.pop("plate_number", f"01A{uuid.uuid4().int % 1000:03d}AA"),
        capacity_kg=kwargs.pop("capacity_kg", Decimal("1000")),
        is_active=kwargs.pop("is_active", True),
        **kwargs,
    )
    db.add(vehicle)
    db.flush()
    return vehicle


def make_address(
    db: Session, user: User | None = None, lat: float = 41.311081, lng: float = 69.240562
) -> Address:
    address = Address(
        user_id=user.id if user else None,
        address_line="Toshkent, test address",
        latitude=Decimal(str(lat)),
        longitude=Decimal(str(lng)),
        location=WKTElement(f"POINT({lng} {lat})", srid=4326),
    )
    db.add(address)
    db.flush()
    return address


def make_farm(
    db: Session,
    farmer: SellerProfile,
    address: Address | None = None,
    lat: float = 41.311081,
    lng: float = 69.240562,
    **kwargs,
) -> Farm:
    farm = Farm(
        farmer_id=farmer.id,
        name=kwargs.pop("name", "Test dala"),
        address_id=address.id if address else None,
        latitude=Decimal(str(lat)),
        longitude=Decimal(str(lng)),
        location=WKTElement(f"POINT({lng} {lat})", srid=4326),
        **kwargs,
    )
    db.add(farm)
    db.flush()
    return farm


def make_category(
    db: Session, name: str = "Sabzavotlar", slug: str | None = None
) -> ProductCategory:
    category = ProductCategory(name=name, slug=slug or f"cat-{uuid.uuid4().hex[:8]}")
    db.add(category)
    db.flush()
    return category


def make_product(
    db: Session, farmer: SellerProfile, category: ProductCategory | None = None, **kwargs
) -> Product:
    category = category or make_category(db)
    product = Product(
        farmer_id=farmer.id,
        seller_id=farmer.id,
        category_id=category.id,
        name=kwargs.pop("name", "Pomidor"),
        slug=kwargs.pop("slug", f"product-{uuid.uuid4().hex[:8]}"),
        price=kwargs.pop("price", Decimal("8000")),
        unit=kwargs.pop("unit", ProductUnit.KG),
        available_quantity=kwargs.pop("available_quantity", Decimal("100")),
        minimum_order_quantity=kwargs.pop("minimum_order_quantity", Decimal("10")),
        status=kwargs.pop("status", ProductStatus.ACTIVE),
        **kwargs,
    )
    db.add(product)
    db.flush()
    return product


def make_cart_item(db: Session, buyer: BuyerProfile, product: Product, **kwargs) -> CartItem:
    """Ensures the buyer has a Cart, then adds a CartItem pointing at
    `product` — the fixture shape CheckoutService reads from."""
    cart = db.query(Cart).filter(Cart.buyer_id == buyer.id).first()
    if cart is None:
        cart = Cart(buyer_id=buyer.id)
        db.add(cart)
        db.flush()

    item = CartItem(
        cart_id=cart.id,
        product_id=product.id,
        quantity=kwargs.pop("quantity", product.minimum_order_quantity),
        price_snapshot=kwargs.pop("price_snapshot", product.price),
        **kwargs,
    )
    db.add(item)
    db.flush()
    return item


def make_order_group(db: Session, buyer: BuyerProfile, **kwargs) -> OrderGroup:
    group = OrderGroup(
        buyer_id=buyer.id,
        group_number=kwargs.pop("group_number", f"GRP-{uuid.uuid4().hex[:10].upper()}"),
        subtotal=kwargs.pop("subtotal", Decimal("100000")),
        total_amount=kwargs.pop("total_amount", Decimal("100000")),
        **kwargs,
    )
    db.add(group)
    db.flush()
    return group


def make_order(
    db: Session,
    buyer: BuyerProfile,
    farmer: SellerProfile,
    pickup_address: Address,
    order_group: OrderGroup | None = None,
    **kwargs,
) -> Order:
    order_group = order_group or make_order_group(db, buyer)
    order = Order(
        order_group_id=order_group.id,
        buyer_id=buyer.id,
        farmer_id=farmer.id,
        seller_id=farmer.id,
        pickup_address_id=pickup_address.id,
        order_number=kwargs.pop("order_number", f"ORD-{uuid.uuid4().hex[:10].upper()}"),
        delivery_method=kwargs.pop("delivery_method", DeliveryMethod.PICKUP),
        subtotal=kwargs.pop("subtotal", Decimal("100000")),
        total_amount=kwargs.pop("total_amount", Decimal("100000")),
        **kwargs,
    )
    db.add(order)
    db.flush()
    return order


def make_order_item(
    db: Session, order: Order, product: Product | None = None, **kwargs
) -> OrderItem:
    item = OrderItem(
        order_id=order.id,
        product_id=product.id if product else None,
        product_name_snapshot=kwargs.pop(
            "product_name_snapshot", product.name if product else "Item"
        ),
        unit_price=kwargs.pop("unit_price", product.price if product else Decimal("8000")),
        quantity=kwargs.pop("quantity", Decimal("10")),
        unit=kwargs.pop("unit", product.unit if product else ProductUnit.KG),
        total_price=kwargs.pop("total_price", Decimal("80000")),
        **kwargs,
    )
    db.add(item)
    db.flush()
    return item


def make_stock_reservation(
    db: Session, product: Product, order_item: OrderItem, **kwargs
) -> StockReservation:
    reservation = StockReservation(
        product_id=product.id,
        order_item_id=order_item.id,
        quantity=kwargs.pop("quantity", order_item.quantity),
        status=kwargs.pop("status", StockReservationStatus.RESERVED),
        expires_at=kwargs.pop("expires_at", datetime.now(UTC)),
        **kwargs,
    )
    db.add(reservation)
    db.flush()
    return reservation


def make_product_review(
    db: Session, buyer: BuyerProfile, product: Product, order_item: OrderItem, **kwargs
) -> ProductReview:
    review = ProductReview(
        product_id=product.id,
        buyer_id=buyer.id,
        order_item_id=order_item.id,
        rating=kwargs.pop("rating", 5),
        **kwargs,
    )
    db.add(review)
    db.flush()
    return review


def make_stock_alert(
    db: Session, buyer: BuyerProfile, product: Product, **kwargs
) -> ProductStockAlert:
    alert = ProductStockAlert(buyer_id=buyer.id, product_id=product.id, **kwargs)
    db.add(alert)
    db.flush()
    return alert


def make_search_history(db: Session, buyer: BuyerProfile, **kwargs) -> SearchHistory:
    entry = SearchHistory(buyer_id=buyer.id, query=kwargs.pop("query", "pomidor"), **kwargs)
    db.add(entry)
    db.flush()
    return entry


def make_delivery_request(db: Session, order: Order, **kwargs) -> DeliveryRequest:
    delivery_request = DeliveryRequest(
        order_id=order.id,
        pickup_location=kwargs.pop("pickup_location", "SRID=4326;POINT(69.2406 41.3111)"),
        destination_location=kwargs.pop("destination_location", "SRID=4326;POINT(69.30 41.35)"),
        cargo_weight_kg=kwargs.pop("cargo_weight_kg", Decimal("100")),
        status=kwargs.pop("status", DeliveryRequestStatus.SEARCHING),
        total_price=kwargs.pop("total_price", Decimal("50000")),
        **kwargs,
    )
    db.add(delivery_request)
    db.flush()
    return delivery_request


def make_driver_offer(
    db: Session, delivery_request: DeliveryRequest, driver: DriverProfile, **kwargs
) -> DriverOffer:
    offer = DriverOffer(
        delivery_request_id=delivery_request.id,
        driver_id=driver.id,
        offered_price=kwargs.pop("offered_price", delivery_request.total_price or Decimal("50000")),
        status=kwargs.pop("status", DriverOfferStatus.SENT),
        sent_at=kwargs.pop("sent_at", datetime.now(UTC)),
        **kwargs,
    )
    db.add(offer)
    db.flush()
    return offer


def make_driver_assignment(
    db: Session, delivery_request: DeliveryRequest, driver: DriverProfile, **kwargs
) -> DriverAssignment:
    assignment = DriverAssignment(
        delivery_request_id=delivery_request.id,
        driver_id=driver.id,
        assigned_at=kwargs.pop("assigned_at", datetime.now(UTC)),
        accepted_at=kwargs.pop("accepted_at", datetime.now(UTC)),
        **kwargs,
    )
    db.add(assignment)
    db.flush()
    return assignment


def make_driver_cooldown(db: Session, driver: DriverProfile, **kwargs) -> DriverCooldown:
    cooldown = DriverCooldown(
        driver_id=driver.id,
        reason=kwargs.pop("reason", "REJECTED_OFFER"),
        expires_at=kwargs.pop("expires_at", datetime.now(UTC) + timedelta(minutes=5)),
        **kwargs,
    )
    db.add(cooldown)
    db.flush()
    return cooldown


def make_conversation(db: Session, **kwargs) -> Conversation:
    conversation = Conversation(
        type=kwargs.pop("type", ConversationType.BUYER_FARMER),
        **kwargs,
    )
    db.add(conversation)
    db.flush()
    return conversation


def make_conversation_participant(
    db: Session, conversation: Conversation, user: User, **kwargs
) -> ConversationParticipant:
    participant = ConversationParticipant(
        conversation_id=conversation.id,
        user_id=user.id,
        role=kwargs.pop("role", ConversationParticipantRole.BUYER),
        **kwargs,
    )
    db.add(participant)
    db.flush()
    return participant


def make_conversation_with_participants(
    db: Session,
    user_a: User,
    role_a: ConversationParticipantRole,
    user_b: User,
    role_b: ConversationParticipantRole,
    **kwargs,
) -> Conversation:
    """Common-case shortcut — a 2-party conversation with both participants
    already attached, which is what almost every chat test needs."""
    conversation = make_conversation(db, **kwargs)
    make_conversation_participant(db, conversation, user_a, role=role_a)
    make_conversation_participant(db, conversation, user_b, role=role_b)
    return conversation


def make_message(db: Session, conversation: Conversation, sender: User, **kwargs) -> Message:
    message = Message(
        conversation_id=conversation.id,
        sender_id=sender.id,
        message_type=kwargs.pop("message_type", MessageType.TEXT),
        content=kwargs.pop("content", "Salom"),
        **kwargs,
    )
    db.add(message)
    db.flush()
    return message


def make_message_attachment(db: Session, message: Message, **kwargs) -> MessageAttachment:
    attachment = MessageAttachment(
        message_id=message.id,
        storage_key=kwargs.pop("storage_key", f"{uuid.uuid4().hex}.jpg"),
        content_type=kwargs.pop("content_type", "image/jpeg"),
        file_size=kwargs.pop("file_size", 12345),
        **kwargs,
    )
    db.add(attachment)
    db.flush()
    return attachment


def make_message_report(db: Session, message: Message, reporter: User, **kwargs) -> MessageReport:
    report = MessageReport(
        message_id=message.id,
        reporter_id=reporter.id,
        reason=kwargs.pop("reason", MessageReportReason.SPAM),
        **kwargs,
    )
    db.add(report)
    db.flush()
    return report


def make_user_block(db: Session, blocker: User, blocked: User, **kwargs) -> UserBlock:
    block = UserBlock(blocker_id=blocker.id, blocked_id=blocked.id, **kwargs)
    db.add(block)
    db.flush()
    return block


def make_notification_type_preference(
    db: Session, user: User, notification_type: NotificationType, **kwargs
) -> NotificationTypePreference:
    pref = NotificationTypePreference(
        user_id=user.id, notification_type=notification_type, **kwargs
    )
    db.add(pref)
    db.flush()
    return pref


def make_notification_template(db: Session, **kwargs) -> NotificationTemplate:
    template = NotificationTemplate(
        type=kwargs.pop("type", NotificationType.SYSTEM_ALERT),
        language=kwargs.pop("language", Language.UZ),
        title=kwargs.pop("title", "Test title"),
        body=kwargs.pop("body", "Test body {{var}}"),
        **kwargs,
    )
    db.add(template)
    db.flush()
    return template


def make_announcement(db: Session, admin: AdminUser, **kwargs) -> Announcement:
    announcement = Announcement(
        title=kwargs.pop("title", "Test announcement"),
        body=kwargs.pop("body", "Test body"),
        target=kwargs.pop("target", AnnouncementTarget.ALL),
        created_by_admin_id=admin.id,
        **kwargs,
    )
    db.add(announcement)
    db.flush()
    return announcement


def make_email_token(db: Session, **kwargs) -> EmailToken:
    token = EmailToken(
        purpose=kwargs.pop("purpose", EmailTokenPurpose.EMAIL_VERIFICATION),
        token_hash=kwargs.pop("token_hash", uuid.uuid4().hex),
        expires_at=kwargs.pop("expires_at", datetime.now(UTC) + timedelta(minutes=60)),
        **kwargs,
    )
    db.add(token)
    db.flush()
    return token


def make_support_ticket_note(
    db: Session, ticket: SupportTicket, admin: AdminUser, **kwargs
) -> SupportTicketNote:
    note = SupportTicketNote(
        ticket_id=ticket.id,
        admin_id=admin.id,
        note=kwargs.pop("note", "Internal note"),
        **kwargs,
    )
    db.add(note)
    db.flush()
    return note


def make_complaint(db: Session, order: Order, created_by: User, **kwargs) -> Complaint:
    complaint = Complaint(
        order_id=order.id,
        created_by_user_id=created_by.id,
        against_user_id=kwargs.pop("against_user_id", None),
        category=kwargs.pop("category", ComplaintCategory.OTHER),
        reason=kwargs.pop("reason", "OTHER"),
        **kwargs,
    )
    db.add(complaint)
    db.flush()
    return complaint


def make_notification(db: Session, user: User, **kwargs) -> Notification:
    notification = Notification(
        user_id=user.id,
        type=kwargs.pop("type", NotificationType.ORDER_CREATED),
        title=kwargs.pop("title", "Test notification"),
        body=kwargs.pop("body", "Test body"),
        **kwargs,
    )
    db.add(notification)
    db.flush()
    return notification


def make_notification_preference(db: Session, user: User, **kwargs) -> NotificationPreference:
    prefs = NotificationPreference(user_id=user.id, **kwargs)
    db.add(prefs)
    db.flush()
    return prefs


def make_user_device(db: Session, user: User, **kwargs) -> UserDevice:
    device = UserDevice(
        user_id=user.id,
        device_token=kwargs.pop("device_token", f"token-{uuid.uuid4().hex[:16]}"),
        platform=kwargs.pop("platform", DevicePlatform.WEB),
        **kwargs,
    )
    db.add(device)
    db.flush()
    return device


def make_outbox_event(db: Session, **kwargs) -> OutboxEvent:
    event = OutboxEvent(
        event_type=kwargs.pop("event_type", "ORDER_TEST"),
        aggregate_type=kwargs.pop("aggregate_type", "order"),
        aggregate_id=kwargs.pop("aggregate_id", uuid.uuid4()),
        payload=kwargs.pop("payload", {}),
        status=kwargs.pop("status", OutboxStatus.PENDING),
        available_at=kwargs.pop("available_at", datetime.now(UTC)),
        **kwargs,
    )
    db.add(event)
    db.flush()
    return event


def make_order_event(db: Session, order: Order, **kwargs) -> OrderEvent:
    event = OrderEvent(
        order_id=order.id,
        event_type=kwargs.pop("event_type", "ORDER_TEST"),
        payload=kwargs.pop("payload", {}),
        **kwargs,
    )
    db.add(event)
    db.flush()
    return event


def make_driver_location_history(
    db: Session, driver: DriverProfile, **kwargs
) -> DriverLocationHistory:
    lat = kwargs.pop("latitude", 41.311081)
    lng = kwargs.pop("longitude", 69.240562)
    entry = DriverLocationHistory(
        driver_id=driver.id,
        delivery_id=kwargs.pop("delivery_id", None),
        location=WKTElement(f"POINT({lng} {lat})", srid=4326),
        latitude=lat,
        longitude=lng,
        recorded_at=kwargs.pop("recorded_at", datetime.now(UTC)),
        **kwargs,
    )
    db.add(entry)
    db.flush()
    return entry


# --- Phase 10: payment, wallet & financial ledger ---------------------------


def make_payment(db: Session, order: Order, **kwargs) -> Payment:
    payment = Payment(
        order_id=order.id,
        order_group_id=kwargs.pop("order_group_id", order.order_group_id),
        buyer_id=kwargs.pop("buyer_id", order.buyer_id),
        amount=kwargs.pop("amount", order.total_amount),
        currency=kwargs.pop("currency", order.currency),
        provider=kwargs.pop("provider", PaymentProviderName.MOCK),
        payment_method=kwargs.pop("payment_method", PaymentMethod.MOCK),
        status=kwargs.pop("status", PaymentStatus.PENDING),
        **kwargs,
    )
    db.add(payment)
    db.flush()
    return payment


def make_paid_payment(db: Session, order: Order, **kwargs) -> Payment:
    return make_payment(
        db,
        order,
        status=kwargs.pop("status", PaymentStatus.PAID),
        paid_at=kwargs.pop("paid_at", datetime.now(UTC)),
        provider_transaction_id=kwargs.pop(
            "provider_transaction_id", f"MOCK-{uuid.uuid4().hex[:16]}"
        ),
        **kwargs,
    )


def make_payment_attempt(db: Session, payment: Payment, **kwargs) -> PaymentAttempt:
    attempt = PaymentAttempt(
        payment_id=payment.id,
        attempt_number=kwargs.pop("attempt_number", 1),
        provider=kwargs.pop("provider", PaymentProviderName.MOCK),
        amount=kwargs.pop("amount", payment.amount),
        currency=kwargs.pop("currency", payment.currency),
        status=kwargs.pop("status", PaymentStatus.PAID),
        **kwargs,
    )
    db.add(attempt)
    db.flush()
    return attempt


def make_wallet(
    db: Session, owner_type: WalletOwnerType, owner_id: uuid.UUID | None, **kwargs
) -> Wallet:
    wallet = Wallet(
        owner_type=owner_type,
        owner_id=owner_id,
        available_balance=kwargs.pop("available_balance", Decimal("0")),
        pending_balance=kwargs.pop("pending_balance", Decimal("0")),
        **kwargs,
    )
    db.add(wallet)
    db.flush()
    return wallet


def make_wallet_transaction(db: Session, wallet: Wallet, **kwargs) -> WalletTransaction:
    amount = kwargs.pop("amount", Decimal("1000"))
    before = kwargs.pop("balance_before", Decimal("0"))
    entry = WalletTransaction(
        wallet_id=wallet.id,
        balance_field=kwargs.pop("balance_field", WalletBalanceField.AVAILABLE),
        amount=amount,
        balance_before=before,
        balance_after=kwargs.pop("balance_after", before + amount),
        **kwargs,
    )
    db.add(entry)
    db.flush()
    return entry


def make_financial_transaction(db: Session, **kwargs) -> FinancialTransaction:
    entry = FinancialTransaction(
        transaction_number=kwargs.pop("transaction_number", f"TXN-{uuid.uuid4().hex[:12].upper()}"),
        type=kwargs.pop("type", LedgerTransactionType.BUYER_PAYMENT),
        reference_type=kwargs.pop("reference_type", "order"),
        reference_id=kwargs.pop("reference_id", uuid.uuid4()),
        from_account=kwargs.pop("from_account", "BUYER:test"),
        to_account=kwargs.pop("to_account", "PLATFORM"),
        amount=kwargs.pop("amount", Decimal("1000")),
        status=kwargs.pop("status", LedgerEntryStatus.POSTED),
        **kwargs,
    )
    db.add(entry)
    db.flush()
    return entry


def make_payout(
    db: Session, owner_type: WalletOwnerType, owner_id: uuid.UUID, wallet: Wallet, **kwargs
) -> Payout:
    payout = Payout(
        owner_type=owner_type,
        owner_id=owner_id,
        wallet_id=wallet.id,
        amount=kwargs.pop("amount", Decimal("100000")),
        destination=kwargs.pop("destination", "8600 1234 5678 9012"),
        status=kwargs.pop("status", PayoutStatus.PENDING),
        **kwargs,
    )
    db.add(payout)
    db.flush()
    return payout


def make_refund(
    db: Session, order: Order, payment: Payment, buyer: BuyerProfile, **kwargs
) -> Refund:
    refund = Refund(
        order_id=order.id,
        payment_id=payment.id,
        buyer_id=buyer.id,
        type=kwargs.pop("type", RefundType.FULL_REFUND),
        reason=kwargs.pop("reason", RefundReason.BUYER_REQUEST),
        amount=kwargs.pop("amount", payment.amount),
        status=kwargs.pop("status", RefundStatus.REFUND_PENDING),
        requested_by_user_id=kwargs.pop("requested_by_user_id", buyer.user_id),
        **kwargs,
    )
    db.add(refund)
    db.flush()
    return refund


def make_financial_audit_log(db: Session, **kwargs) -> FinancialAuditLog:
    log = FinancialAuditLog(
        action=kwargs.pop("action", "PAYMENT_CREATED"),
        reference_type=kwargs.pop("reference_type", "payment"),
        reference_id=kwargs.pop("reference_id", uuid.uuid4()),
        **kwargs,
    )
    db.add(log)
    db.flush()
    return log


# --- Phase 11: admin panel, RBAC & platform management ----------------------
#
# `admin_roles`/`permissions`/`role_permissions` are seeded once by the
# Phase 11 migration itself (`d0f2a4b6c8e0`'s data seed) as part of the
# session-scoped `alembic upgrade head` the `db` fixture runs against — they
# are NOT per-test data and are never rolled back mid-session. So
# `make_admin_user` looks the role up rather than creating one: this also
# means every test exercises the *real* production permission grants per
# role, which is exactly what spec §76's role-separation tests need to
# verify against.


def make_admin_user(
    db: Session,
    *,
    role_name: AdminRoleName = AdminRoleName.SUPER_ADMIN,
    password: str = "TestPass123!",
    **kwargs,
) -> AdminUser:
    role = db.query(AdminRole).filter_by(name=role_name).one()
    user = make_user(db, UserRole.ADMIN)
    admin_user = AdminUser(
        user_id=user.id,
        email=kwargs.pop("email", f"admin-{uuid.uuid4().hex[:8]}@test.local"),
        password_hash=hash_password(password),
        admin_role_id=role.id,
        status=kwargs.pop("status", AdminUserStatus.ACTIVE),
        **kwargs,
    )
    db.add(admin_user)
    db.flush()
    return admin_user


def make_audit_log(db: Session, admin: AdminUser, **kwargs) -> AuditLog:
    log = AuditLog(
        admin_id=admin.id,
        performed_by_user_id=admin.user_id,
        action=kwargs.pop("action", "USER_STATUS_BLOCKED"),
        entity_type=kwargs.pop("entity_type", "user"),
        **kwargs,
    )
    db.add(log)
    db.flush()
    return log


def make_support_ticket(db: Session, user: User, **kwargs) -> SupportTicket:
    ticket = SupportTicket(
        user_id=user.id,
        ticket_number=kwargs.pop("ticket_number", f"TKT-{uuid.uuid4().hex[:10].upper()}"),
        category=kwargs.pop("category", SupportTicketCategory.ORDER),
        subject=kwargs.pop("subject", "Test ticket"),
        description=kwargs.pop("description", "Something needs help"),
        priority=kwargs.pop("priority", SupportTicketPriority.NORMAL),
        status=kwargs.pop("status", SupportTicketStatus.OPEN),
        **kwargs,
    )
    db.add(ticket)
    db.flush()
    return ticket


def make_support_ticket_with_conversation(db: Session, user: User, **kwargs) -> SupportTicket:
    """Mirrors what `SupportService.create()` actually does — a ticket
    with its own `type=SUPPORT` conversation + the filing user already
    attached as a participant — for tests exercising ticket messaging
    without going through the full service call."""
    conversation = make_conversation(db, type=ConversationType.SUPPORT)
    role = kwargs.pop("participant_role", ConversationParticipantRole.BUYER)
    make_conversation_participant(db, conversation, user, role=role)
    ticket = make_support_ticket(db, user, conversation_id=conversation.id, **kwargs)
    return ticket


def make_platform_setting(db: Session, **kwargs) -> PlatformSetting:
    setting = PlatformSetting(
        key=kwargs.pop("key", f"test_setting_{uuid.uuid4().hex[:6]}"),
        value=kwargs.pop("value", "0.05"),
        type=kwargs.pop("type", SettingValueType.DECIMAL),
        **kwargs,
    )
    db.add(setting)
    db.flush()
    return setting


def make_feature_flag(db: Session, **kwargs) -> FeatureFlag:
    flag = FeatureFlag(
        key=kwargs.pop("key", f"TEST_FLAG_{uuid.uuid4().hex[:6].upper()}"),
        name=kwargs.pop("name", "Test flag"),
        is_enabled=kwargs.pop("is_enabled", False),
        **kwargs,
    )
    db.add(flag)
    db.flush()
    return flag


def make_background_job(db: Session, **kwargs) -> BackgroundJob:
    job = BackgroundJob(
        job_name=kwargs.pop("job_name", "jobs.test_job"),
        status=kwargs.pop("status", BackgroundJobStatus.FAILED),
        **kwargs,
    )
    db.add(job)
    db.flush()
    return job


def make_report_export(db: Session, **kwargs) -> ReportExport:
    export = ReportExport(
        report_type=kwargs.pop("report_type", "orders"),
        format=kwargs.pop("format", ExportFormat.CSV),
        status=kwargs.pop("status", ExportStatus.PENDING),
        **kwargs,
    )
    db.add(export)
    db.flush()
    return export


def make_farmer_document(db: Session, farmer: SellerProfile, **kwargs) -> FarmerDocument:
    document = FarmerDocument(
        farmer_id=farmer.id,
        document_type=kwargs.pop("document_type", FarmerDocumentType.ID),
        file_url=kwargs.pop("file_url", "https://example.com/doc.pdf"),
        status=kwargs.pop("status", DocumentStatus.PENDING),
        **kwargs,
    )
    db.add(document)
    db.flush()
    return document


# -- Phase 15: analytics, BI & business intelligence --------------------


def make_region(db: Session, **kwargs) -> Region:
    suffix = uuid.uuid4().hex[:6].upper()
    region = Region(
        name=kwargs.pop("name", f"Test Region {suffix}"),
        code=kwargs.pop("code", suffix),
        aliases=kwargs.pop("aliases", "test region,test"),
        **kwargs,
    )
    db.add(region)
    db.flush()
    return region


def make_analytics_event(db: Session, **kwargs) -> AnalyticsEvent:
    event = AnalyticsEvent(
        event_id=kwargs.pop("event_id", str(uuid.uuid4())),
        event_type=kwargs.pop("event_type", AnalyticsEventType.ORDER_CREATED),
        actor_type=kwargs.pop("actor_type", AnalyticsActorType.SYSTEM),
        entity_type=kwargs.pop("entity_type", AnalyticsEntityType.ORDER),
        **kwargs,
    )
    db.add(event)
    db.flush()
    return event


def make_driver_session(db: Session, driver: DriverProfile, **kwargs) -> DriverSession:
    session = DriverSession(driver_id=driver.id, **kwargs)
    db.add(session)
    db.flush()
    return session


def make_alert_rule(db: Session, **kwargs) -> AnalyticsAlertRule:
    rule = AnalyticsAlertRule(
        metric=kwargs.pop("metric", "cancellation_rate"),
        operator=kwargs.pop("operator", AlertOperator.GT),
        threshold=kwargs.pop("threshold", 15),
        severity=kwargs.pop("severity", AlertSeverity.WARNING),
        **kwargs,
    )
    db.add(rule)
    db.flush()
    return rule


def make_scheduled_report(db: Session, admin_user_id: uuid.UUID, **kwargs) -> ScheduledReport:
    schedule = ScheduledReport(
        admin_id=admin_user_id,
        report_type=kwargs.pop("report_type", "sales_report"),
        format=kwargs.pop("format", ExportFormat.CSV),
        frequency=kwargs.pop("frequency", ReportFrequency.DAILY),
        next_run_at=kwargs.pop("next_run_at", datetime.now(UTC)),
        **kwargs,
    )
    db.add(schedule)
    db.flush()
    return schedule


def make_metric_definition(db: Session, **kwargs) -> MetricDefinition:
    metric = MetricDefinition(
        metric_name=kwargs.pop("metric_name", f"test_metric_{uuid.uuid4().hex[:6]}"),
        description=kwargs.pop("description", "A test metric"),
        formula=kwargs.pop("formula", "SUM(x)"),
        source=kwargs.pop("source", "test"),
        owner=kwargs.pop("owner", "analytics"),
        **kwargs,
    )
    db.add(metric)
    db.flush()
    return metric


def make_driver_daily_metric(db: Session, driver: DriverProfile, **kwargs) -> DriverDailyMetric:
    metric = DriverDailyMetric(driver_id=driver.id, date=kwargs.pop("date"), **kwargs)
    db.add(metric)
    db.flush()
    return metric


def make_farmer_daily_metric(db: Session, farmer: SellerProfile, **kwargs) -> FarmerDailyMetric:
    metric = FarmerDailyMetric(farmer_id=farmer.id, date=kwargs.pop("date"), **kwargs)
    db.add(metric)
    db.flush()
    return metric


def make_buyer_daily_metric(db: Session, buyer: BuyerProfile, **kwargs) -> BuyerDailyMetric:
    metric = BuyerDailyMetric(buyer_id=buyer.id, date=kwargs.pop("date"), **kwargs)
    db.add(metric)
    db.flush()
    return metric


def make_product_daily_metric(db: Session, product: Product, **kwargs) -> ProductDailyMetric:
    metric = ProductDailyMetric(product_id=product.id, date=kwargs.pop("date"), **kwargs)
    db.add(metric)
    db.flush()
    return metric


def make_region_daily_metric(db: Session, region: Region, **kwargs) -> RegionDailyMetric:
    metric = RegionDailyMetric(region_id=region.id, date=kwargs.pop("date"), **kwargs)
    db.add(metric)
    db.flush()
    return metric
