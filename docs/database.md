# Agrosotib — Database

PostgreSQL 16 + PostGIS. 85 tables (all UUID-keyed except `platform_settings`/
`feature_flags`, which use their `key` string as primary key — see §14, and
`financial_daily_metrics`, which uses `date` — see §18.3);
every table except the append-only ones (`order_items`, `order_status_history`,
`driver_offers`, `driver_locations`, `transactions`, `ratings`,
`notifications`, `favorites`, `admin_actions`, `product_images`,
`order_events`, `outbox_events`, `driver_location_history`,
`financial_transactions`, `payment_attempts`, `payment_webhooks`,
`financial_audit_logs`, `audit_logs`, `admin_refresh_tokens`,
`daily_analytics`, `stock_reservations`,
`product_stock_alerts`, `buyer_search_history`, `messages`,
`message_attachments`, `message_reports`, `support_ticket_notes`,
`analytics_events`, `driver_sessions`, `analytics_alerts`) carries
`created_at`/`updated_at` (`timestamptz`) — `product_reviews` is the one
Phase 12 table that isn't append-only (a buyer can edit/delete their own
review) and does carry both. `delivery_messages` and `support_ticket_messages`
(both append-only) were retired in Phase 14 — see §17.5. Schema lives in
[`backend/app/models/`](../backend/app/models/) (SQLAlchemy 2.0) and is
versioned through Alembic — see §9.

## 1. Entity flows

The four flows the platform is built around:

```mermaid
flowchart LR
    U1[User] --> F[FarmerProfile] --> P[Product] --> OI[OrderItem] --> O[Order]
    U2[User] --> B[BuyerProfile] --> C[Cart] --> OG[OrderGroup] --> O
    U3[User] --> D[DriverProfile] --> V[Vehicle]
    D --> DA[DriverAssignment]
    O --> PAY[Payment] --> TXN[Transaction]
    O --> DR[DeliveryRequest] --> DO[DriverOffer] --> DA
```

- **User → Farmer → Product → Order**: a farmer lists products; a buyer's
  order captures each product as a price/name-snapshotted `OrderItem`.
- **User → Buyer → Cart → OrderGroup → Order**: a buyer accumulates
  `CartItem`s; checkout groups them by farmer into one `OrderGroup` holding
  one `Order` (+ `OrderItem`s) per farmer (Phase 7, `docs/business-logic.md` §9).
- **User → Driver → Vehicle → Delivery**: a driver's vehicle capacity gates
  which `DeliveryRequest`s they can be offered; accepting one creates a
  `DriverAssignment`.
- **Order → Payment → Transaction**: a `Payment` captures money coming in;
  every resulting ledger movement (buyer payment, platform commission,
  farmer payout, driver payout, refund) is a separate `Transaction` row —
  see §5.
- **Order → Delivery → DriverOffer → DriverAssignment**: `AGROSOTIB_DRIVER`
  orders spawn a `DeliveryRequest`, which fans out `DriverOffer`s to
  candidate drivers; the accepted one becomes the single `DriverAssignment`.

## 2. Full ER diagram

```mermaid
erDiagram
    USERS ||--o| FARMER_PROFILES : has
    USERS ||--o| BUYER_PROFILES : has
    USERS ||--o| DRIVER_PROFILES : has
    USERS ||--o{ ADDRESSES : owns
    USERS ||--o{ NOTIFICATIONS : receives
    USERS ||--o{ RATINGS : "gives/receives"
    USERS ||--o{ COMPLAINTS : "files/named_in"
    USERS ||--o{ TRANSACTIONS : party_to
    USERS ||--o{ ADMIN_ACTIONS : performs

    FARMER_PROFILES ||--o{ FARMS : owns
    FARMER_PROFILES ||--o{ PRODUCTS : lists
    FARMER_PROFILES ||--o{ FAVORITES : favorited_by
    FARMS ||--o{ PRODUCTS : grows
    ADDRESSES ||--o{ FARMS : geocodes

    DRIVER_PROFILES ||--o{ VEHICLES : owns
    VEHICLES ||--o{ VEHICLE_DOCUMENTS : has
    DRIVER_PROFILES ||--o{ DRIVER_LOCATIONS : pings

    PRODUCT_CATEGORIES ||--o{ PRODUCTS : categorizes
    PRODUCTS ||--o{ PRODUCT_IMAGES : has
    PRODUCTS ||--o{ FAVORITES : favorited_by

    BUYER_PROFILES ||--o| CARTS : has
    CARTS ||--o{ CART_ITEMS : contains
    PRODUCTS ||--o{ CART_ITEMS : referenced_by
    BUYER_PROFILES ||--o{ ORDER_GROUPS : checks_out
    ORDER_GROUPS ||--|{ ORDERS : splits_into
    BUYER_PROFILES ||--o{ FAVORITES : has

    ADDRESSES ||--o{ ORDERS : "pickup/delivery"
    ORDERS ||--|{ ORDER_ITEMS : contains
    ORDERS ||--o{ ORDER_STATUS_HISTORY : logs
    PRODUCTS ||--o{ ORDER_ITEMS : referenced_by

    ORDERS ||--o| DELIVERY_REQUESTS : may_have
    DELIVERY_REQUESTS ||--o{ DRIVER_OFFERS : sends
    DELIVERY_REQUESTS ||--o| DRIVER_ASSIGNMENTS : results_in
    DRIVER_PROFILES ||--o{ DRIVER_OFFERS : receives
    DRIVER_PROFILES ||--o{ DRIVER_ASSIGNMENTS : fulfills

    ORDERS ||--o{ PAYMENTS : paid_by
    ORDERS ||--o{ TRANSACTIONS : ledgered_by
    PAYMENTS ||--o{ TRANSACTIONS : produces

    ORDERS ||--o{ RATINGS : rated_on
    ORDERS ||--o{ COMPLAINTS : disputed_via

    ORDERS ||--o{ ORDER_EVENTS : logs
    USERS ||--o{ ORDER_EVENTS : acts_on
    USERS ||--o| NOTIFICATION_PREFERENCES : configures
    USERS ||--o{ USER_DEVICES : registers
    DRIVER_PROFILES ||--o{ DRIVER_LOCATION_HISTORY : pings
    DELIVERY_REQUESTS ||--o{ DRIVER_LOCATION_HISTORY : during

    PAYMENTS ||--o{ PAYMENT_ATTEMPTS : attempts
    PAYMENTS ||--o{ REFUNDS : refunded_by
    ORDERS ||--o{ FINANCIAL_TRANSACTIONS : ledgered_by
    FARMER_PROFILES ||--o| WALLETS : holds
    DRIVER_PROFILES ||--o| WALLETS : holds
    WALLETS ||--o{ WALLET_TRANSACTIONS : logs
    WALLETS ||--o{ PAYOUTS : withdraws_from
```

## 3. Table reference

Every column, type, and constraint below matches the models 1:1 — see the
linked file for the authoritative definition (defaults/`server_default`
values omitted here for brevity where obvious).

| Table | Key columns | Notable constraints |
|---|---|---|
| [`users`](../backend/app/models/user.py) | `phone` (unique), `full_name`, `role?` (null until `/auth/select-role`), `is_active`, `is_verified`, `status` (ACTIVE/BLOCKED/SUSPENDED), `status_reason?`, `email?` (unique among non-null), `is_email_verified`, `preferred_language` (UZ/RU/EN, default UZ) | `is_active` stays the sole login gate (unchanged since Phase 3); `status`/`status_reason` are the richer admin-facing picture on top (Phase 11 spec §9). `email`/`is_email_verified` (Phase 14 spec §73) are optional — this is still a phone+OTP-first system, email is only ever used for notification delivery, never login |
| [`refresh_tokens`](../backend/app/models/refresh_token.py) | `user_id`, `token_hash` (unique, SHA-256 of the JWT — raw token never stored), `jti` (unique), `expires_at`, `revoked_at?`, `device_info?`, `ip_address?` | rotation sets `revoked_at` on the old row (Phase 3) |
| [`addresses`](../backend/app/models/address.py) | `user_id?` (indexed), `title?`, `address_line`, `city?`, `district?`, `latitude`, `longitude`, `location` (geography Point), `is_default` (at most one true per user, enforced by `AddressService`) | GIST(`location`) |
| [`farmer_profiles`](../backend/app/models/farmer.py) | `user_id` (unique), `business_name`, `description?`, `rating`, `total_sales`, `verification_status`, `status` (ACTIVE/SUSPENDED) | `rating` 0–5, indexed `verification_status`/`status`/`created_at`, GIN trigram on `business_name` (search) |
| [`farms`](../backend/app/models/farmer.py) | `farmer_id`, `name`, `description?`, `address_id?`, `area_hectare?`, `location?`, `latitude?`, `longitude?` (plain columns mirroring `location` for cheap API reads), `is_active` (soft-delete) | GIST(`location`), indexed `farmer_id` |
| [`buyer_profiles`](../backend/app/models/buyer.py) | `user_id` (unique), `company_name`, `business_type` (RESTAURANT/SHOP/SUPERMARKET/CAFE/HOTEL/CANTEEN/OTHER), `tax_id?`, `description?`, `rating`, `status` (ACTIVE/SUSPENDED) | `rating` 0–5, indexed `business_type`/`status`/`created_at`, GIN trigram on `company_name` (search) |
| [`driver_profiles`](../backend/app/models/driver.py) | `user_id` (unique), `license_number?`, `verification_status`, `status`, `admin_status` (ACTIVE/SUSPENDED), `rating`, `total_deliveries`, `acceptance_rate`, `current_location?`, `current_location_updated_at?` | `rating` 0–5, `acceptance_rate` 0–100, GIST(`current_location`), indexed `verification_status`/`admin_status`; `admin_status` mirrors farmer/buyer suspension (Phase 11 spec §14), independent of the `status` operational state machine |
| [`vehicles`](../backend/app/models/driver.py) | `driver_id`, `vehicle_type`, `brand?`, `model?`, `plate_number` (unique), `capacity_kg`, `year?`, `is_active` | `capacity_kg` > 0, indexed `driver_id`/`vehicle_type`/`is_active` |
| [`vehicle_documents`](../backend/app/models/driver.py) | `vehicle_id`, `document_type`, `document_number?`, `file_url`, `status`, `expires_at?` | an expired document doesn't flip `vehicles.is_active` automatically — checked live at matching time (`VehicleRepository.has_expired_document`, Phase 8 spec §8) |
| [`driver_locations`](../backend/app/models/driver.py) | `driver_id`, `location`, `latitude`, `longitude`, `accuracy?`, `speed?`, `heading?`, `recorded_at` | GIST(`location`), indexed `driver_id`/`recorded_at`, append-only breadcrumb history — see §4. `accuracy` (Phase 13 spec §77) is client-reported GPS accuracy in meters, display-only, never used to filter matching |
| [`product_categories`](../backend/app/models/product.py) | `name`, `slug` (unique), `description?`, `is_active`, `parent_id?` (self-FK, `SET NULL`), `image_url?`, `sort_order` | nested-ready (Phase 11 spec §18); indexed `parent_id` |
| [`products`](../backend/app/models/product.py) | `farmer_id`, `farm_id?`, `category_id`, `name`, `slug` (unique), `price`, `currency`, `unit`, `available_quantity`, `minimum_order_quantity`, `harvest_date?`, `delivery_available`, `pickup_available`, `status`, `moderation_status` (PENDING/APPROVED/REJECTED/SUSPENDED), `rejection_reason?`, `view_count`, `average_rating?`, `review_count`, `search_vector` (generated) | `price` > 0, `available_quantity` ≥ 0, `minimum_order_quantity` > 0; `search_vector` is a Postgres `GENERATED ALWAYS AS (to_tsvector('simple', name \|\| description)) STORED` column, GIN-indexed for full-text search (§8); indexed `price`/`created_at`/`harvest_date`/`moderation_status`. `moderation_status` defaults APPROVED (Phase 11 spec §16-17, admin content moderation, independent of the farmer-controlled `status`) — every marketplace-facing query additionally requires `moderation_status == APPROVED`. `average_rating`/`review_count` are denormalized from `product_reviews` (Phase 12 spec §14-15, §63), recomputed on every review write |
| [`product_images`](../backend/app/models/product.py) | `product_id`, `image_url`, `sort_order` | — |
| [`carts`](../backend/app/models/cart.py) | `buyer_id` (unique) | one active cart per buyer |
| [`cart_items`](../backend/app/models/cart.py) | `cart_id`, `product_id`, `quantity`, `price_snapshot` | unique(`cart_id`,`product_id`), `quantity` > 0, indexed `product_id` |
| [`order_groups`](../backend/app/models/order_group.py) | `buyer_id`, `group_number` (unique), `subtotal`, `delivery_fee`, `platform_fee`, `total_amount`, `currency`, `status`, `idempotency_key?` | all money columns ≥ 0; unique(`buyer_id`,`idempotency_key`) makes a retried `Idempotency-Key` checkout return the original group instead of creating a duplicate |
| [`orders`](../backend/app/models/order.py) | `order_group_id`, `buyer_id`, `farmer_id`, `pickup_address_id`, `delivery_address_id?`, `order_number` (unique), `delivery_method`, `status`, `subtotal`, `delivery_fee`, `platform_fee`, `total_amount`, `currency`, `buyer_note?`, `farmer_note?`, `cancellation_reason?`, `confirmed_at?`, `cancelled_at?`, `completed_at?`, `pickup_code_hash?`, `pickup_code_expires_at?`, `pickup_code_attempts` | all money columns ≥ 0, indexed `order_group_id`. `pickup_code_hash` (Phase 12 spec §69-70) mirrors `delivery_requests.delivery_code_hash` but for `DeliveryMethod.PICKUP` orders, which have no `DeliveryRequest` row to hang it off of |
| [`order_items`](../backend/app/models/order.py) | `order_id`, `product_id?`, `product_name_snapshot`, `unit_price`, `quantity`, `unit`, `total_price` | `unit_price`/`quantity` > 0; `product_id` is `SET NULL` on product deletion — snapshot columns are the source of truth (§4) |
| [`order_status_history`](../backend/app/models/order.py) | `order_id`, `old_status?`, `new_status`, `changed_by_user_id?`, `note?` | — |
| [`delivery_requests`](../backend/app/models/delivery.py) | `order_id` (unique), `pickup_location`, `destination_location`, `cargo_weight_kg`, `cargo_volume?`, `vehicle_type_required?`, `distance_km?`, `base_price?`, `distance_price?`, `weight_price?`, `vehicle_fee?`, `urgency_fee?`, `total_price?`, `status`, `delivery_code_hash?`, `delivery_code_expires_at?`, `delivery_code_attempts`, `search_attempts` | `cargo_weight_kg` > 0, GIST(`pickup_location`), GIST(`destination_location`); `delivery_code_hash` is a SHA-256 hash — the plaintext code is never persisted (Phase 8 spec §33-34) |
| [`driver_offers`](../backend/app/models/delivery.py) | `delivery_request_id`, `driver_id`, `offered_price`, `distance_to_pickup_km?`, `driver_earning?`, `estimated_arrival_minutes?`, `status` (SENT/ACCEPTED/REJECTED/EXPIRED/CANCELLED), `rejection_reason?`, `sent_at`, `responded_at?` | indexed `delivery_request_id`/`driver_id`/`status`. `driver_earning`/`estimated_arrival_minutes` (Phase 13 spec §33-35) are computed once at offer-creation time via the same `driver_payout_split()` used at completion, so the pre-accept number can never diverge from the real payout; null only for offers created before this phase |
| [`driver_assignments`](../backend/app/models/delivery.py) | `delivery_request_id`, `driver_id`, `assignment_type` (DRIVER_ACCEPT/ADMIN_ASSIGN/REASSIGNMENT/AUTO_DISPATCH), `idempotency_key?`, `assigned_at`, `accepted_at?`, `arrived_at?`, `picked_up_at?`, `started_at?`, `completed_at?`, `cancelled_at?`, `cancellation_reason?` | **not** unique on `delivery_request_id` any more (Phase 8) — a driver cancellation (§51) closes one row and a fresh one is created for whichever driver accepts next; at most one row per request has `cancelled_at IS NULL AND completed_at IS NULL` at a time, app-enforced. `assignment_type` (Phase 13 spec §31-32) records how the assignment happened — `AUTO_DISPATCH` is reserved/unused (same precedent as `DriverStatus.ON_DELIVERY`, nothing currently sets it since dispatch always goes through an offer+accept). `idempotency_key` + a partial unique index on (`driver_id`,`idempotency_key`) `WHERE idempotency_key IS NOT NULL` makes a retried accept return the original assignment instead of erroring |
| [`payments`](../backend/app/models/payment.py) | `order_id`, `order_group_id?`, `buyer_id`, `amount`, `currency`, `provider`, `payment_method`, `provider_transaction_id?` (spec's `provider_payment_id`), `status`, `idempotency_key?`, `refunded_amount`, `paid_at?`, `failed_at?` | `amount`/`refunded_amount` ≥ 0, unique(`buyer_id`,`idempotency_key`) |
| [`payment_attempts`](../backend/app/models/payment.py) | `payment_id`, `attempt_number`, `provider`, `provider_payment_id?`, `amount`, `currency`, `status`, `error_code?`, `error_message?` | unique(`payment_id`,`attempt_number`) — Phase 10 spec §16-17 |
| [`payment_webhooks`](../backend/app/models/payment.py) | `provider`, `event_id`, `event_type`, `provider_payment_id?`, `payload` (jsonb), `signature_valid`, `processed`, `processed_at?` | unique(`provider`,`event_id`) — webhook idempotency, Phase 10 spec §13 |
| [`transactions`](../backend/app/models/payment.py) | `payment_id?`, `order_id`, `user_id`, `type`, `amount`, `currency`, `description?` | append-only ledger — **superseded by `financial_transactions` as of Phase 10** (kept for its Phase 7-9 rows only, see §13 |
| [`financial_transactions`](../backend/app/models/ledger.py) | `transaction_number` (unique), `type`, `reference_type`, `reference_id`, `from_account`, `to_account`, `amount`, `currency`, `status` (POSTED/REVERSED), `reversal_of_id?`, `entry_metadata?` (jsonb) | **immutable** — never `UPDATE`/`DELETE`d, only new rows (Phase 10 spec §18-21, §13 below) |
| [`wallets`](../backend/app/models/wallet.py) | `owner_type` (FARMER/DRIVER/PLATFORM), `owner_id?` (null only for the PLATFORM singleton), `currency`, `available_balance`, `pending_balance` | both balances ≥ 0, unique(`owner_type`,`owner_id`) |
| [`wallet_transactions`](../backend/app/models/wallet.py) | `wallet_id`, `balance_field` (AVAILABLE/PENDING), `amount` (signed), `balance_before`, `balance_after`, `financial_transaction_id?`, `description?` | append-only, always written under a row lock on `wallets` — Phase 10 spec §25-26 |
| [`payouts`](../backend/app/models/payout.py) | `owner_type`, `owner_id`, `wallet_id`, `amount`, `currency`, `destination`, `status`, `failed_reason?`, `processed_at?`, `processed_by_admin_id?` | `amount` > 0 |
| [`refunds`](../backend/app/models/refund.py) | `order_id`, `payment_id`, `buyer_id`, `order_item_id?`, `type` (FULL/PARTIAL), `reason`, `amount`, `currency`, `status`, `requested_by_user_id`, `reviewed_by_admin_id?`, `admin_note?`, `provider_refund_id?`, `reviewed_at?`, `refunded_at?` | `amount` > 0, validated against the payment's remaining refundable balance at request *and* approval time |
| [`financial_audit_logs`](../backend/app/models/financial_audit_log.py) | `action`, `reference_type`, `reference_id`, `performed_by_user_id?` (null = system), `amount?`, `currency?`, `log_metadata?` (jsonb) | Phase 10 spec §50 |
| [`ratings`](../backend/app/models/rating.py) | `order_id`, `from_user_id`, `to_user_id`, `rating`, `review?` | `rating` 1–5, unique(`order_id`,`from_user_id`,`to_user_id`) |
| [`notifications`](../backend/app/models/notification.py) | `user_id`, `type`, `title`, `body`, `data?` (jsonb), `channel` (IN_APP/PUSH/SMS/EMAIL/TELEGRAM, default IN_APP), `status` (PENDING/SENT/DELIVERED/FAILED/READ, default SENT), `is_read`, `read_at?` | `channel`/`status` (Phase 14 spec §26-27) added on top of the existing row — the overwhelming majority of pre-Phase-14 rows are IN_APP/SENT since that's this table's original and only durable channel |
| [`favorites`](../backend/app/models/favorite.py) | `buyer_id`, `product_id?`, `farmer_id?` | exactly one of `product_id`/`farmer_id`; partial-unique per target |
| [`complaints`](../backend/app/models/complaint.py) | `order_id`, `created_by_user_id`, `against_user_id?`, `category?` (LATE/RUDE_BEHAVIOR/DAMAGE/WRONG_DELIVERY/OTHER), `reason`, `description?`, `status`, `admin_note?` | `category` (Phase 13 spec §57) added on top of the pre-existing scaffolding — see §16.4 for why this table had a model/schema but no working service until this phase |
| [`admin_actions`](../backend/app/models/admin_action.py) | `admin_user_id`, `action`, `entity_type`, `entity_id?`, `description?` | audit log, `entity_type`+`entity_id` is a polymorphic reference (no DB FK) |
| [`outbox_events`](../backend/app/models/outbox_event.py) | `event_type`, `aggregate_type`, `aggregate_id`, `payload` (jsonb), `status` (PENDING/PROCESSING/PROCESSED/FAILED), `attempts`, `available_at`, `processed_at?`, `last_error?`, `resolved_at?` | outbox pattern (Phase 9 spec §6-9) — written in the same transaction as the domain change it describes; see §12. `resolved_at` (Phase 11 spec §43) is an admin bookkeeping flag independent of `status` — acknowledges a FAILED row without retrying it |
| [`order_events`](../backend/app/models/order_event.py) | `order_id`, `event_type`, `actor_id?`, `payload` (jsonb) | append-only per-order event log, `id` doubles as the spec's `event_id`; indexed `order_id`, `(order_id, created_at)` |
| [`notification_preferences`](../backend/app/models/notification_preference.py) | `user_id` (unique), `in_app`, `push`, `sms`, `email`, `telegram` (all boolean) | defaults in/push/email=true, sms/telegram=false (Phase 9 spec §28) |
| [`user_devices`](../backend/app/models/user_device.py) | `user_id`, `device_token`, `platform` (WEB/ANDROID/IOS), `last_seen_at`, `is_active` | unique(`user_id`,`device_token`); revoked (not deleted) on logout |
| [`driver_location_history`](../backend/app/models/driver_location_history.py) | `driver_id`, `delivery_id?`, `location`, `latitude`, `longitude`, `speed?`, `heading?`, `recorded_at` | per-*delivery* breadcrumb (distinct from `driver_locations`, which is per-*driver* — see §6); GIST(`location`), indexed `driver_id`+`recorded_at`, `delivery_id`+`recorded_at` |
| [`admin_roles`](../backend/app/models/admin_rbac.py) | `name` (unique, one of the 6 fixed `AdminRoleName` values), `description?` | seeded once by the Phase 11 migration's own data seed — see §14 |
| [`permissions`](../backend/app/models/admin_rbac.py) | `code` (unique, e.g. `"farmers.verify"`), `description?` | seeded once, same as `admin_roles` |
| [`role_permissions`](../backend/app/models/admin_rbac.py) | `admin_role_id`, `permission_id` | composite PK, no surrogate `id`; many-to-many join |
| [`admin_users`](../backend/app/models/admin_rbac.py) | `user_id` (unique FK `users.id`), `email` (unique), `password_hash`, `admin_role_id`, `status` (ACTIVE/BLOCKED), `failed_login_attempts`, `locked_until?`, `last_login_at?`, `last_login_ip?`, `two_factor_enabled` | back-office identity, separate from phone+OTP `users` (Phase 11 spec §1) but always linked 1:1 to one; indexed `email`/`status` |
| [`admin_refresh_tokens`](../backend/app/models/admin_rbac.py) | `admin_user_id`, `token_hash` (unique, SHA-256), `jti` (unique), `expires_at`, `revoked_at?`, `device_info?`, `ip_address?` | mirrors `refresh_tokens` exactly, scoped to `admin_users.id` instead of `users.id` — kept as a separate table so an admin's back-office session and their (if any) linked marketplace-user session are never comingled in one table |
| [`audit_logs`](../backend/app/models/audit_log.py) | `admin_id?`, `performed_by_user_id?`, `action`, `entity_type`, `entity_id?`, `old_value?` (jsonb), `new_value?` (jsonb), `ip_address?`, `user_agent?` | **immutable** — no `update`/`delete` in the repository (Phase 11 spec §44-46); at least one of `admin_id`/`performed_by_user_id` is always set (§14) |
| [`support_tickets`](../backend/app/models/support_ticket.py) | `user_id`, `ticket_number` (unique, `TKT-{...}`), `category`, `subject`, `description`, `priority` (LOW/NORMAL/HIGH/URGENT), `status` (OPEN/IN_PROGRESS/WAITING_USER/RESOLVED/CLOSED), `assigned_admin_id?`, `conversation_id?` (unique), `sla_due_at?`, `escalated_at?` | indexed `user_id`/`priority`/`status`/`assigned_admin_id`/`sla_due_at`. `conversation_id` (Phase 14 spec §42-43) points at the ticket's own `type=SUPPORT` `Conversation` — see §17.5 for why `support_ticket_messages` (below, Phase 11) was retired |
| ~~`support_ticket_messages`~~ | — | **Retired in Phase 14** (migration `a8c0e2f4b6d8`) — support messaging now flows through `messages` via `support_tickets.conversation_id`, same table every other chat type uses. Kept here as a historical marker, not a live table |
| ~~`delivery_messages`~~ | — | **Retired in Phase 14** (migration `a8c0e2f4b6d8`) — buyer↔driver chat now flows through `messages` via a `type=BUYER_DRIVER` `Conversation` (`order_id` set), same table every other chat type uses. Kept here as a historical marker, not a live table |
| [`conversations`](../backend/app/models/conversation.py) | `type` (BUYER_FARMER/BUYER_DRIVER/FARMER_DRIVER/SUPPORT), `order_id?`, `delivery_id?`, `status` (ACTIVE/READ_ONLY/CLOSED) | one conversation per (type, order/delivery) pair, get-or-created lazily by `ConversationService.get_or_create()` (Phase 14 spec §5-8); `status` is set explicitly by `ConversationService.close()`, but writability is additionally computed live off the linked order's status — see §17.2 |
| [`conversation_participants`](../backend/app/models/conversation.py) | `conversation_id`, `user_id`, `role` (BUYER/FARMER/DRIVER/ADMIN/SUPPORT_AGENT), `joined_at`, `last_read_at?` | unique(`conversation_id`,`user_id`); `last_read_at` is the ENTIRE read-receipt mechanism for this app — see §17.1 for why there's no separate `message_read_status` table |
| [`messages`](../backend/app/models/conversation.py) | `conversation_id`, `sender_id`, `message_type` (TEXT/IMAGE/FILE/LOCATION/SYSTEM), `content`, `reply_to_id?`, `client_message_id?`, `message_metadata?` (jsonb), `created_at`, `edited_at?`, `deleted_at?` | unique(`conversation_id`,`client_message_id`) for send-idempotency (NULLs don't constrain, so this only binds rows that set a value — Phase 14 spec §16, §37); indexed (`conversation_id`,`created_at`); `deleted_at` is a soft-delete, the row stays for audit/report purposes |
| [`message_attachments`](../backend/app/models/message_attachment.py) | `message_id`, `content_type`, `file_size`, `storage_path` | served only via a short-lived HMAC-signed URL through `GET /api/v1/attachments/{id}`, never a static mount — see §17.6 |
| [`message_reports`](../backend/app/models/message_report.py) | `message_id`, `reporter_id`, `reason` (SPAM/HARASSMENT/FRAUD/INAPPROPRIATE/OTHER), `note?` | admin-reviewed via `GET /admin/messages/reports` (Phase 14 spec §24) |
| [`user_blocks`](../backend/app/models/user_block.py) | `blocker_id`, `blocked_id` | unique(`blocker_id`,`blocked_id`); enforced in `MessageService._assert_not_blocked()` in both directions, EXCEPT it's skipped entirely for a conversation tied to a still-live order — see §17.3 |
| [`notification_type_preferences`](../backend/app/models/notification_type_preference.py) | `user_id`, `notification_type`, `in_app_enabled?`, `push_enabled?`, `email_enabled?`, `sms_enabled?` (all nullable bool) | unique(`user_id`,`notification_type`); a NULL column means "inherit the global `notification_preferences` toggle" — see §17.4 for the full two-layer resolution model |
| [`notification_templates`](../backend/app/models/notification_template.py) | `type`, `language` (UZ/RU/EN), `title`, `body`, `variables?` (jsonb) | unique(`type`,`language`); rendered via `render_template()`'s safe `{{var}}` substitution (unresolved vars left literal, never eval'd). Seeded for 4 types only (NEW_CHAT_MESSAGE/SUPPORT_REPLY/SYSTEM_ANNOUNCEMENT/SECURITY_ALERT), UZ only — deliberately not a retrofit of the ~30 pre-existing hardcoded notification call sites, see §17.4 |
| [`announcements`](../backend/app/models/announcement.py) | `title`, `body`, `target` (BUYERS/FARMERS/DRIVERS/ALL), `scheduled_at?`, `expires_at?`, `sent_at?`, `created_by_admin_id?` | `AnnouncementService.send_due()` is an idempotent sweep gated by `sent_at IS NULL` — a re-run of the same 60s Celery beat job never double-sends (Phase 14 spec §77-79) |
| [`email_tokens`](../backend/app/models/email_token.py) | `user_id?`, `admin_user_id?`, `purpose` (EMAIL_VERIFICATION/PASSWORD_RESET), `token_hash`, `expires_at`, `used_at?` | exactly one of `user_id`/`admin_user_id` is set (mirrors the `support_ticket_messages`-era `sender_user_id`/`sender_admin_id` idiom); single-use hashed random token, serves both admin password reset and regular-user email verification — see §17.7 for why regular users don't get password reset |
| [`support_ticket_notes`](../backend/app/models/support_ticket_note.py) | `ticket_id`, `admin_id`, `note` | a WHOLLY SEPARATE table from `messages` — never a boolean flag on a user-facing row — specifically so a future query bug can never accidentally leak an internal note into a user-facing response, see §17.8 |
| [`platform_settings`](../backend/app/models/platform_setting.py) | `key` (PK, string), `value` (text), `type` (STRING/INTEGER/DECIMAL/BOOLEAN/JSON), `description?`, `updated_by?`, `updated_at` | admin-editable runtime view/override layer — see §14 for what does and doesn't read from it |
| [`feature_flags`](../backend/app/models/platform_setting.py) | `key` (PK, string), `name`, `is_enabled`, `description?`, `updated_by?`, `updated_at` | `MAINTENANCE_MODE` is one row here, not a separate mechanism (spec §58) |
| [`daily_analytics`](../backend/app/models/daily_analytics.py) | `date` (PK), `total_orders`, `completed_orders`, `cancelled_orders`, `gmv`, `revenue`, `new_users`, `new_farmers`, `new_buyers`, `new_drivers`, `completed_deliveries`, `refunds_total` | one pre-aggregated row per day, written by `jobs.daily_analytics_job`; idempotent upsert by `date` |
| [`background_jobs`](../backend/app/models/background_job.py) | `job_name`, `status` (PENDING/RUNNING/SUCCESS/FAILED), `attempts`, `error?`, `last_retry_at?`, `finished_at?` | generic Celery-task run log (spec §42) — distinct from `outbox_events`, which is per-*event* delivery tracking (§43); indexed `job_name`/`status` |
| [`report_exports`](../backend/app/models/report_export.py) | `admin_id?`, `performed_by_user_id?`, `report_type`, `format` (CSV/XLSX), `status` (PENDING/PROCESSING/READY/FAILED), `filters?` (jsonb), `file_url?`, `error?`, `completed_at?` | spec §59-60; indexed `admin_id` |
| [`farmer_documents`](../backend/app/models/farmer_document.py) | `farmer_id`, `document_type` (ID/BUSINESS_DOCUMENT/FARM_CERTIFICATE/OTHER), `document_number?`, `file_url`, `status`, `expires_at?` | mirrors `vehicle_documents` (Phase 8); indexed `farmer_id` |
| [`stock_reservations`](../backend/app/models/stock_reservation.py) | `product_id`, `order_item_id`, `quantity`, `status` (RESERVED/RELEASED/SOLD), `expires_at` | `quantity` > 0, indexed `product_id`/`order_item_id`/`status`/(`status`,`expires_at`) — the release worker's query (Phase 12 spec §36-38, §15.2) |
| [`product_reviews`](../backend/app/models/product_review.py) | `product_id`, `buyer_id`, `order_item_id` (unique), `rating`, `comment?`, `images?` (jsonb list of URLs) | `rating` 1–5; unique(`order_item_id`) — one review per purchased item (Phase 12 spec §14-15, §15.3) |
| [`product_stock_alerts`](../backend/app/models/product_stock_alert.py) | `buyer_id`, `product_id`, `notified_at?` | unique(`buyer_id`,`product_id`); `notified_at` resets to NULL when the product goes back out of stock, so one subscription fires on every future restock (Phase 12 spec §52-53) |
| [`buyer_search_history`](../backend/app/models/search_history.py) | `buyer_id`, `query` | indexed (`buyer_id`,`created_at`); logged best-effort from `GET /products`/`GET /marketplace/search` for an authenticated buyer (Phase 12 spec §7) |
| [`driver_cooldowns`](../backend/app/models/driver_cooldown.py) | `driver_id`, `reason` (string, e.g. `"REJECTED_OFFER"`), `started_at`, `expires_at` | indexed (`driver_id`,`expires_at`) — a driver who just rejected an offer is excluded from ANY new offer for `driver_reject_cooldown_seconds`, not just re-offers on the same delivery request (Phase 13 spec §27-28, §16.2) |
| [`analytics_events`](../backend/app/models/analytics_event.py) | `event_id` (unique), `event_type` (25-value enum, spec §2), `user_id?`, `actor_type` (BUYER/FARMER/DRIVER/ADMIN/SYSTEM), `entity_type` (9-value enum), `entity_id?`, `metadata?` (jsonb, column literally named `metadata` — mapped as `metadata_` in Python since `metadata` is reserved on `Base`), `timestamp` | the raw event stream every Phase 15 aggregation reads from; idempotent on `event_id` (spec §4) — see §18.1. Deliberately separate from `outbox_events`/`order_events` (Phase 9), which serve realtime fan-out and per-order audit respectively, not general cross-entity analytics |
| [`driver_sessions`](../backend/app/models/driver_session.py) | `driver_id`, `started_at`, `ended_at?`, `duration_seconds?` | one open row (`ended_at IS NULL`) at a time per driver; opened/closed by `DriverSessionService` on every AVAILABLE↔OFFLINE transition (spec §14) — a genuine gap before this phase, see §18.2 |
| [`regions`](../backend/app/models/region.py) | `name` (unique), `code` (unique), `aliases?`, `is_active` | Uzbekistan's 14 administrative regions + one `UNK` sentinel, seeded once by migration `b0d2f4a6c8e1`; no polygon boundary data — see §18.4 |
| [`driver_daily_metrics`](../backend/app/models/driver_daily_metric.py) | `driver_id`, `date`, `total_jobs`, `completed_jobs`, `cancelled_jobs`, `acceptance_rate`, `completion_rate`, `earnings`, `distance_km`, `online_seconds` | unique(`driver_id`,`date`); written by `jobs.daily_entity_metrics` for the previous Tashkent-local day |
| [`farmer_daily_metrics`](../backend/app/models/farmer_daily_metric.py) | `farmer_id`, `date`, `orders`, `cancelled_orders`, `units_sold`, `revenue` | unique(`farmer_id`,`date`) |
| [`buyer_daily_metrics`](../backend/app/models/buyer_daily_metric.py) | `buyer_id`, `date`, `orders`, `cancelled_orders`, `spending` | unique(`buyer_id`,`date`) |
| [`product_daily_metrics`](../backend/app/models/product_daily_metric.py) | `product_id`, `date`, `views`, `orders`, `units_sold`, `revenue`, `cancellations` | unique(`product_id`,`date`); `views` comes from `analytics_events` (PRODUCT_VIEWED) in that day's window, not `products.view_count` (an all-time counter with no date dimension) |
| [`region_daily_metrics`](../backend/app/models/region_daily_metric.py) | `region_id`, `date`, `orders`, `gmv`, `revenue`, `drivers_count`, `farmers_count`, `deliveries_count` | unique(`region_id`,`date`); `region_id` is always set (unresolved addresses roll up under the `UNK` sentinel, never NULL) |
| [`financial_daily_metrics`](../backend/app/models/financial_daily_metric.py) | `date` (PK), `gmv`, `revenue`, `commission`, `delivery_revenue`, `refunds`, `driver_payouts`, `farmer_payouts`, `net_revenue`, `reconciliation_diff`, `reconciled` | ledger-derived, deliberately a SEPARATE table from the order-derived `daily_analytics` (Phase 11) so the two can be diffed — see §18.3 |
| [`hourly_metrics`](../backend/app/models/hourly_metric.py) | `date`, `hour` (0-23), `orders`, `delivery_requests`, `available_drivers`, `completed_deliveries` | unique(`date`,`hour`), Tashkent-local hour; `available_drivers` is a live snapshot at job-run time, not a true historical reconstruction |
| [`analytics_alert_rules`](../backend/app/models/analytics_alert.py) | `metric` (free string, e.g. `"cancellation_rate"`), `operator` (GT/LT/GTE/LTE/EQ), `threshold`, `severity` (INFO/WARNING/CRITICAL), `enabled` | `metric` resolves against a fixed dict in `AnalyticsAlertService`, not an enum — mirrors `OutboxEvent.event_type`'s free-string precedent so the metric catalogue can grow without a migration |
| [`analytics_alerts`](../backend/app/models/analytics_alert.py) | `rule_id`, `metric`, `value`, `threshold`, `severity`, `message`, `acknowledged_at?`, `acknowledged_by_admin_id?` (→`users.id`, see §18.5) | one fired instance per rule-trip, re-fire gated by `alert_recheck_cooldown_minutes` (spec §61-64) |
| [`scheduled_reports`](../backend/app/models/scheduled_report.py) | `admin_id` (→`users.id`), `report_type`, `format` (CSV/XLSX/PDF), `frequency` (DAILY/WEEKLY/MONTHLY), `filters?` (jsonb), `deliver_email`, `next_run_at`, `last_run_at?`, `is_active` | the same idempotent-sweep pattern `announcements.send_due()` established in Phase 14 (spec §71-72) — see §18.6 |
| [`metrics_dictionary`](../backend/app/models/metrics_dictionary.py) | `metric_name` (unique), `description`, `formula`, `source`, `owner` | documentation-as-data (spec §92-93); never read by business logic, only by `GET /admin/analytics/metrics-dictionary` |

`addresses` also gained a nullable `region_id` FK (→`regions.id`) this phase — see §18.4.

Enum values for every `role`/`status`/`type` column are defined once in
[`app/models/enums.py`](../backend/app/models/enums.py) and reused across
tables (e.g. `verification_status` backs both `farmer_profiles` and
`driver_profiles`).

## 4. Order item snapshotting

`order_items.product_name_snapshot` / `unit_price` / `unit` are captured at
order-creation time and never re-read from `products`. `product_id` is
nullable with `ON DELETE SET NULL`, so a farmer editing or deleting a
product afterwards can never retroactively change — or break — a past
order. `tests/test_orders.py::test_order_item_snapshot_survives_product_changes`
exercises exactly this.

## 5. Financial ledger (legacy — superseded by §13)

`payments` records money coming in from a buyer. Every resulting movement was
originally recorded as its own immutable `transactions` row — rows are never
updated or corrected in place, only offset with a new row (e.g.
`type=REFUND`):

| `type` | Meaning |
|---|---|
| `BUYER_PAYMENT` | Full amount charged to the buyer |
| `PLATFORM_COMMISSION` | Agrosotib's cut (default 7%, admin-configurable — docs/business-logic.md §6) |
| `FARMER_PAYOUT` | `subtotal - commission` credited to the farmer |
| `DRIVER_PAYOUT` | Delivery fee credited to the driver (`AGROSOTIB_DRIVER` orders) |
| `REFUND` | Reversal of any of the above |

`tests/test_ratings_transactions.py::test_commission_transaction_ledger`
verifies `commission + farmer_payout == subtotal` end to end.

As of Phase 10, every write above still happens exactly as described (kept
for backward compatibility with the two existing readers,
`farmer_service.get_dashboard()` and `driver_earnings_service.py`), but is no
longer the source of truth for anything new. The full double-entry ledger,
wallets, payouts, and refunds live in `financial_transactions` / `wallets` /
`wallet_transactions` / `payouts` / `refunds` — see §13.

## 6. Driver location: live vs. history

Two different tables serve two different access patterns (docs/architecture.md §7):

- **`driver_profiles.current_location`** — one row per driver, overwritten
  on every location ping, GIST-indexed. This is what the driver-matching
  nearby-search query reads (`ST_DWithin` against *this* column, not
  `driver_locations`). In production the very latest fix is also cached in
  Redis by the matching service so a match doesn't wait on a Postgres round
  trip.
- **`driver_locations`** — append-only breadcrumb history for
  analytics/replay/dispute resolution, one stream per *driver* (not tied to
  a specific delivery). Never queried on the matching hot path.
- **`driver_location_history`** (Phase 9) — a second append-only breadcrumb
  table, one stream per *delivery* (`delivery_id`, nullable) — what a future
  "replay this delivery's route" feature or per-delivery analytics would
  read, distinct from `driver_locations`' driver-wide idle-time signal.

Both breadcrumb tables are pruned by `workers/location_cleanup_worker.py`
(`LOCATION_HISTORY_RETENTION_DAYS`, default 30) — see §12.

## 7. Order status state machine

```
PENDING → CONFIRMED → FARMER_ACCEPTED → PREPARING → READY_FOR_PICKUP
  → [PICKUP] → COMPLETED
  → [FARMER_DELIVERY] → DELIVERED → COMPLETED
  → [AGROSOTIB_DRIVER] → DRIVER_SEARCHING → DRIVER_ASSIGNED → DRIVER_ARRIVED
       → PICKED_UP → IN_TRANSIT → DELIVERED → COMPLETED
PENDING / CONFIRMED / FARMER_ACCEPTED → CANCELLED (boshqa bosqichlarda taqiqlangan)
DRIVER_ASSIGNED / DRIVER_ARRIVED → DRIVER_SEARCHING (driver bekor qilsa — Phase 8 spec §51, order o'zi bekor bo'lmaydi, faqat qayta qidiruv boshlanadi)
```

Every transition is appended to `order_status_history`; the legal transition
graph is enforced in `OrderStatusService.transition()`
(`backend/app/services/order_status_service.py`, Phase 7) — no route or
service ever assigns `Order.status` directly. `PREPARING` and
`READY_FOR_PICKUP` were added to the `order_status` Postgres enum by
migration `f7b9d1c3e5a8` (§9); `order_status_history.old_status`/`new_status`
share that same enum type. The `DRIVER_ASSIGNED/DRIVER_ARRIVED →
DRIVER_SEARCHING` back-edge was added in Phase 8 for driver-cancellation
reassignment (`DeliveryService.cancel()`).

`OrderGroup.status` (`PENDING`/`PROCESSING`/`COMPLETED`/
`PARTIALLY_COMPLETED`/`CANCELLED`) is derived from its member orders'
statuses after every transition (`OrderStatusService.recompute_group_status()`)
— never set directly, and not itself part of the transition graph above.

## 8. Indexing strategy

- **GIST** — `addresses.location`, `farms.location`,
  `driver_profiles.current_location`, `driver_locations.location`,
  `delivery_requests.pickup_location`, `delivery_requests.destination_location`,
  `driver_location_history.location`
- **B-tree** — `users.phone` (unique), `users.role`, `products.farmer_id`,
  `products.category_id`, `products.status`, `products.price`,
  `products.created_at`, `products.harvest_date`, `cart_items.product_id`,
  `orders.buyer_id`, `orders.farmer_id`, `orders.status`,
  `orders.created_at`, `orders.order_group_id`, `order_groups.buyer_id`,
  `order_groups.status`, `driver_profiles.status`,
  `driver_profiles.verification_status`, `vehicles.driver_id`,
  `vehicles.vehicle_type`, `vehicles.is_active`, `driver_locations.driver_id`,
  `driver_locations.recorded_at`, `delivery_requests.status`,
  `driver_offers.driver_id`, `driver_offers.status`,
  `driver_offers.delivery_request_id`, `driver_assignments.driver_id`,
  `driver_assignments.delivery_request_id`,
  `farmer_profiles.verification_status`/`status`/`created_at`,
  `farms.farmer_id`, `buyer_profiles.business_type`/`status`/`created_at`,
  `addresses.user_id`, `notifications.user_id`/`is_read`/`created_at`,
  `outbox_events.event_type`/`aggregate_id`/`(status, available_at)`,
  `order_events.order_id`/`(order_id, created_at)`,
  `user_devices.user_id`,
  `driver_location_history.recorded_at`/`(driver_id, recorded_at)`/
  `(delivery_id, recorded_at)`, `payments.order_group_id`/`buyer_id`/
  `status`/`provider_transaction_id`, `payment_attempts.payment_id`,
  `financial_transactions.type`/`(reference_type, reference_id)`/
  `created_at`, `wallets.owner_type`/`owner_id`, `payouts.owner_type`/
  `owner_id`/`status`/`created_at`, `refunds.order_id`/`status`,
  `financial_audit_logs.action`/`reference_id`/`created_at`,
  `admin_users.email`/`status`, `admin_refresh_tokens.admin_user_id`/
  `expires_at`/`revoked_at`, `audit_logs.admin_id`/`performed_by_user_id`/
  `action`/`entity_type`/`entity_id`/`created_at`,
  `support_tickets.user_id`/`priority`/`status`/`assigned_admin_id`,
  `support_ticket_messages.ticket_id`, `background_jobs.job_name`/`status`,
  `report_exports.admin_id`, `farmer_documents.farmer_id`,
  `product_categories.parent_id`, `products.moderation_status`,
  `driver_profiles.admin_status`, `users.status`,
  `stock_reservations.product_id`/`order_item_id`/`status`/
  `(status, expires_at)`, `product_reviews.product_id`/`buyer_id`,
  `product_stock_alerts.buyer_id`/`product_id`,
  `buyer_search_history.(buyer_id, created_at)`, and every foreign key
- **GIN trigram** (`pg_trgm`) — `farmer_profiles.business_name`,
  `buyer_profiles.company_name`, for the admin list endpoints'
  `ILIKE '%...%'` search (docs/api.md §2-3)
- **GIN full-text** (`to_tsvector`) — `products.search_vector`, backing the
  marketplace `?q=` search (docs/api.md, Products section)
- **Partial unique** — `favorites (buyer_id, product_id) WHERE product_id IS NOT NULL`
  and the equivalent for `farmer_id`, since a plain unique constraint
  doesn't dedupe correctly when one of the two columns is always NULL

## 9. Migrations

All schema changes are versioned through **Alembic**
(`backend/alembic/versions/`) — the schema is never hand-edited in a live
database. From `backend/`:

```bash
# apply all pending migrations
alembic upgrade head

# roll back the most recent migration
alembic downgrade -1

# generate a new migration after changing app/models/*.py
alembic revision --autogenerate -m "describe the change"
```

Fourteen revisions so far, chained in order:

1. **`a1c2e3f4b5d6_initial_schema`** — enables `postgis`/`pg_trgm`, creates
   all 19 enum types up front (several reused across tables, e.g.
   `verification_status`), then all 27 Phase 2 tables in dependency order.
2. **`b2d4f6a8c0e2_add_refresh_tokens`** — adds `refresh_tokens`, and makes
   `users.role` nullable (a new user has no role until `/auth/select-role`).
3. **`c3e5f7a9d1b3_farmer_module`** — adds `farmer_profiles.status`
   (ACTIVE/SUSPENDED) with a `farmer_status` enum, indexes
   `farmer_profiles.verification_status`/`status`/`created_at` plus a GIN
   trigram index on `business_name` for admin search, and adds
   `farms.latitude`/`longitude`/`is_active` (soft-delete) plus an index on
   `farms.farmer_id`.
4. **`d4f6a8c0e2b4_buyer_module`** — widens the `business_type` enum with
   `HOTEL`/`CANTEEN` (`ALTER TYPE ... ADD VALUE`; downgrade remaps any such
   rows to `OTHER` and rebuilds the type with the original 5 values, since
   Postgres has no `DROP VALUE`), adds `buyer_profiles.status`
   (ACTIVE/SUSPENDED), indexes `buyer_profiles.business_type`/`status`/
   `created_at` plus a GIN trigram index on `company_name`, and adds
   `addresses.is_default` plus an index on `addresses.user_id`.
5. **`e5a7c9b1d3f6_product_marketplace`** — adds `products.view_count` and
   a generated `products.search_vector` `tsvector` column (Postgres
   `GENERATED ALWAYS AS (...) STORED`, hand-written via `op.execute` since
   Alembic has no first-class construct for generated columns) with a GIN
   index, plus B-tree indexes on `products.price`/`created_at`/`harvest_date`
   and `cart_items.product_id`.
6. **`f7b9d1c3e5a8_order_checkout_system`** — widens `order_status` with
   `PREPARING`/`READY_FOR_PICKUP` and `notification_type` with
   `ORDER_CANCELLED`/`ORDER_READY`/`NEW_ORDER` (both `ALTER TYPE ... ADD
   VALUE`, both rebuilt on downgrade — no native `DROP VALUE`), creates
   `order_groups` + the new `order_group_status`/`cancellation_reason` enum
   types, and adds `orders.order_group_id` (NOT NULL — safe because no
   checkout endpoint existed before this migration, so the table is always
   empty when it runs), renames `orders.notes` to `buyer_note`, and adds
   `orders.farmer_note`/`cancellation_reason`/`confirmed_at`/`cancelled_at`/
   `completed_at`.
7. **`a4c6e8b0d2f4_driver_logistics_engine`** — widens `driver_offer_status`
   with `CANCELLED`, creates the `driver_cancellation_reason` enum, drops
   `driver_assignments`' one-row-per-request unique constraint in favor of
   an index (reassignment support, §7 above) and adds its
   `cancellation_reason`/`arrived_at`/`picked_up_at` columns, adds indexes
   on `driver_profiles.verification_status`, `vehicles.driver_id`/
   `vehicle_type`/`is_active`, and `driver_locations.driver_id`, and adds
   `delivery_requests.delivery_code_hash`/`delivery_code_expires_at`/
   `delivery_code_attempts`/`search_attempts`.
8. **`b6d8f0a2c4e6_realtime_notification_engine`** — widens
   `notification_type` with `ORDER_COMPLETED`/`PAYMENT_SUCCESS`/
   `PAYMENT_FAILED`/`JOB_CANCELLED`/`JOB_UPDATED`/`DELIVERY_REMINDER`/
   `DELIVERY_DELAY_WARNING`, creates the `outbox_status`/`device_platform`
   enums, and creates `outbox_events`, `order_events`,
   `notification_preferences`, `user_devices`, and `driver_location_history`
   (see §3 and §12).
9. **`c8e0a2b4d6f8_payment_wallet_ledger`** — widens `payment_status` with
   `CANCELLED`/`REFUND_PENDING`/`PARTIALLY_REFUNDED` and `notification_type`
   with `REFUND_REQUESTED`/`REFUND_COMPLETED`/`REFUND_FAILED`/
   `EARNING_CREATED`/`PAYOUT_CREATED`/`PAYOUT_COMPLETED`/`PAYOUT_FAILED`
   (both `ALTER TYPE ... ADD VALUE`, both rebuilt on downgrade), creates the
   `payment_method`, `ledger_transaction_type`, `ledger_entry_status`,
   `wallet_owner_type`, `wallet_balance_field`, `payout_status`,
   `refund_type`, `refund_reason`, `refund_status` enums, creates
   `payment_attempts`, `payment_webhooks`, `financial_transactions`,
   `wallets`, `wallet_transactions`, `payouts`, `refunds`, and
   `financial_audit_logs`, and adds `payments.order_group_id`/
   `payment_method`/`idempotency_key` (unique per buyer)/`refunded_amount`/
   `failed_at` (see §3 and §13).
10. **`d0f2a4b6c8e0_admin_panel_rbac`** — widens `notification_type` with
    `SUPPORT_REPLY`/`SYSTEM_ALERT` and `user_account_status` doesn't exist
    yet at this point so it's created fresh (`ALTER TYPE` for the former,
    both rebuilt on downgrade), creates the `admin_role_name`,
    `admin_user_status`, `driver_admin_status`, `farmer_document_type`,
    `product_moderation_status`, `product_rejection_reason`,
    `support_ticket_category`, `support_ticket_status`,
    `support_ticket_priority`, `support_message_sender_type`,
    `setting_value_type`, `background_job_status`, `export_format`,
    `export_status`, `user_account_status` enums, creates `admin_roles`,
    `permissions`, `role_permissions`, `admin_users`,
    `admin_refresh_tokens`, `audit_logs`, `support_tickets`,
    `support_ticket_messages`, `platform_settings`, `feature_flags`,
    `daily_analytics`, `background_jobs`, `report_exports`, and
    `farmer_documents`, **seeds data** (the 6 fixed admin roles + the full
    permission catalog + each role's default grants — `op.bulk_insert`,
    not `INSERT`, so the rows carry real generated UUIDs), and adds
    `driver_profiles.admin_status`, `product_categories.parent_id`/
    `image_url`/`sort_order`, `products.moderation_status`/
    `rejection_reason`, `outbox_events.resolved_at`, and
    `users.status`/`status_reason` (see §3 and §14).
11. **`e2f4a6c8b0d2_marketplace_search_cart_checkout`** — widens
    `notification_type` with `PRODUCT_BACK_IN_STOCK` (`ALTER TYPE`, rebuilt
    on downgrade), creates the `stock_reservation_status` enum, creates
    `stock_reservations`, `product_reviews`, `product_stock_alerts`, and
    `buyer_search_history`, and adds `products.average_rating`/
    `review_count` and `orders.pickup_code_hash`/`pickup_code_expires_at`/
    `pickup_code_attempts` (see §3 and §15).
12. **`f4a6c8b0d2e4_driver_marketplace_smart_dispatch`** — widens
    `notification_type` with `NEW_CHAT_MESSAGE`/`NO_DRIVER_AVAILABLE` and
    `delivery_request_status` with `FAILED` (both `ALTER TYPE`, rebuilt on
    downgrade), creates the `assignment_type`/`complaint_category` enums,
    creates `driver_cooldowns` and `delivery_messages`, and adds
    `driver_locations.accuracy`, `driver_offers.driver_earning`/
    `estimated_arrival_minutes`, `driver_assignments.assignment_type`/
    `idempotency_key` (+ a partial unique index on (`driver_id`,
    `idempotency_key`) `WHERE idempotency_key IS NOT NULL`), and
    `complaints.category` (see §3 and §16).
13. **`a8c0e2f4b6d8_communication_chat_notifications_support`** — creates
    the `conversation_type`, `conversation_status`,
    `conversation_participant_role`, `message_type`,
    `message_report_reason`, `notification_status`, `notification_channel`,
    `language`, `announcement_target`, `email_token_purpose` enums, widens
    `notification_type` with `SECURITY_ALERT`/`SYSTEM_ANNOUNCEMENT` (`ALTER
    TYPE`, rebuilt on downgrade), creates `conversations`,
    `conversation_participants`, `messages`, `message_attachments`,
    `message_reports`, `user_blocks`, `notification_type_preferences`,
    `notification_templates`, `announcements`, `email_tokens`, and
    `support_ticket_notes`, **drops** `delivery_messages` and
    `support_ticket_messages` (both recreated in full on downgrade), and
    adds `notifications.channel`/`status`, `users.email`/
    `is_email_verified`/`preferred_language`, and
    `support_tickets.ticket_number`/`conversation_id`/`sla_due_at`/
    `escalated_at` (see §3 and §17).
14. **`b0d2f4a6c8e1_analytics_bi_engine`** — widens `export_format` with
    `PDF` (`ALTER TYPE`, rebuilt on downgrade — any `PDF` rows remapped to
    `CSV` first), creates the `analytics_event_type`, `analytics_actor_type`,
    `analytics_entity_type`, `alert_operator`, `alert_severity`,
    `report_frequency` enums, creates `regions`, `analytics_events`,
    `driver_sessions`, `driver_daily_metrics`, `farmer_daily_metrics`,
    `buyer_daily_metrics`, `product_daily_metrics`, `region_daily_metrics`,
    `financial_daily_metrics`, `hourly_metrics`, `analytics_alert_rules`,
    `analytics_alerts`, `scheduled_reports`, and `metrics_dictionary`,
    adds `addresses.region_id`, **seeds** the 14 Uzbekistan regions + `UNK`
    sentinel, the initial `metrics_dictionary` rows, and three new
    `analytics.financial`/`analytics.export`/`analytics.alerts` permission
    codes (granted to SUPER_ADMIN/ADMIN, `analytics.financial` also to
    FINANCE_MANAGER — via `INSERT ... SELECT` against `admin_roles.name`
    rather than a Python-side fetch, so it still generates correctly
    offline) (see §3 and §18).

Every revision's `upgrade()` and `downgrade()` was verified with
`alembic upgrade head --sql` / `alembic downgrade <rev>:base --sql` (offline
SQL generation) during development; running them against a live database
requires Postgres + PostGIS, e.g. via `docker compose up -d postgres` (see
root [README.md](../README.md)).

## 10. Seed data

`backend/scripts/seed.py` inserts product categories and one approved test
user per role (farmer/buyer/driver/admin, phone-based per the app's OTP
auth design) with a minimal profile, farm, vehicle, and two sample products.
Idempotent — safe to run more than once:

```bash
cd backend
python -m scripts.seed
```

## 11. Tests

`backend/tests/` needs a real Postgres + PostGIS instance
(`TEST_DATABASE_URL`, defaults to the `agrosotib_test` database next to the
dev one). The DB-backed fixtures run the actual Alembic migration up to
`head` once per test session and back down to `base` afterwards, so the
suite also exercises the migration itself in both directions:

```bash
cd infra && docker compose up -d postgres
cd ../backend
pip install -r requirements-dev.txt
pytest
```

`tests/test_schemas.py` validates the Pydantic layer only and needs no
database — useful for a fast inner loop (`pytest tests/test_schemas.py`).

## 12. Event system & outbox pattern (Phase 9)

Every `OrderStatusService.transition()` call — the single choke point every
order status change already went through (Phase 7) — now also writes two
rows in the same DB transaction as the status change itself:

- **`order_events`** — an append-only audit log of that order's lifecycle,
  read by `GET /orders/{id}/events` (missed-event catch-up, spec §55) and
  `GET /events` (cursor-paginated, scoped to the caller's own orders).
- **`outbox_events`** — the durable outbox row. `workers/outbox_worker.py`
  (a Celery task, `jobs.outbox_processor`) claims `PENDING` rows and fans
  each one out to the target user(s)' non-in-app notification channels
  (push/SMS/email/telegram, per `notification_preferences`) — retrying with
  backoff (`OUTBOX_RETRY_SECONDS`, default `30,60,120,300`) up to
  `OUTBOX_MAX_ATTEMPTS` before marking it `FAILED` (visible at
  `GET /admin/events/failed`).

Because both writes happen inside the original transaction, a rollback
(e.g. a failed validation later in the same request) takes them with it —
no event is ever recorded for a change that didn't actually happen.

The **realtime WebSocket push** (`ORDER_STATUS_CHANGED` to the `order:{id}`/
`delivery:{id}`/`user:{id}` channels a client has subscribed to) is handled
separately from the outbox: `EventService` buffers `(channel, payload)`
pairs on the SQLAlchemy `Session.info` dict, and a global `after_commit`
hook (`app/core/realtime_hooks.py`) flushes them the instant — and only if —
the transaction actually commits. This keeps realtime delivery correct
(no push for a rolled-back change) without requiring the ~10 services that
call `transition()` to become `async` or remember an extra step. In-app
`Notification` rows for order/driver events are still created synchronously
by the triggering service (unchanged since Phase 7/8); the outbox's job is
the durable, retryable *fan-out* to the other channels, not re-implementing
that already-working path. See `backend/app/services/event_service.py` and
`docs/business-logic.md` §12 for the full flow and the honesty notes on
single-process WebSocket delivery.

## 13. Payment, wallet & financial ledger (Phase 10)

**Double-entry, one row per movement.** `financial_transactions` is the
source of truth for every money movement in the system. Unlike the legacy
`transactions` table (§5), each row names *both* sides of the movement —
`from_account`/`to_account` string pairs like `"BUYER:{uuid}"`,
`"FARMER:{uuid}"`, `"DRIVER:{uuid}"`, `"PLATFORM"` — rather than being one
leg of a conventional debit/credit pair. Rows are immutable by convention:
`FinancialTransactionRepository` (`app/repositories/ledger_repository.py`)
exposes no `update`/`delete` method at all. Correcting a posted entry means
calling `LedgerService.reverse()`, which inserts a *new* row with the
accounts swapped and `reversal_of_id` pointing at the original, and flips
the original's `status` from `POSTED` to `REVERSED` — the only field ever
touched on an existing row.

**Why two ledgers coexist.** The legacy `transactions` writes (§5) are left
completely untouched at their four existing call sites so that every
Phase 7-9 reader and test keeps working unmodified. Every Phase 10 feature —
wallets, payouts, refunds, reconciliation, the admin finance dashboard —
reads exclusively from `financial_transactions`. New code should never read
`transactions`; it exists only for `farmer_service.get_dashboard()` and
`driver_earnings_service.py`, which will migrate off it in a later phase.

**Wallets: pending vs. available.** `wallets` (one row per
`(owner_type, owner_id)`, plus a single owner-less `PLATFORM` row) tracks
two balances, each with its own `pending_balance_non_negative`/
`available_balance_non_negative` CHECK constraint. A farmer's earning is
credited `PENDING` the moment a payment succeeds (`PaymentService._post_to_
ledger`), then moved to `AVAILABLE` when the order reaches `COMPLETED`
(`OrderStatusService._release_farmer_earning`) — or reversed back to zero if
the order is instead `CANCELLED` from a post-payment state
(`_reverse_farmer_pending_earning`). A driver's earning follows the same
pending→available shape but entirely within `DeliveryService.complete()`:
credited `PENDING` at `DELIVERED`, moved to `AVAILABLE` at `COMPLETED`, both
in the same method call — no cross-call state assumption, unlike the farmer
case. Every balance mutation is logged to `wallet_transactions`
(`balance_before`/`balance_after`, which `balance_field` moved, and a link
back to the `financial_transactions` row that caused it) and goes through a
`SELECT ... FOR UPDATE` row lock (`WalletRepository.lock_by_owner`) so
concurrent requests against the same wallet serialize correctly.

**Payouts debit immediately.** `PayoutService.request()` calls
`WalletService.debit_available()` — itself lock-then-check — synchronously
at request time, not at admin-completion time. This makes the request call
itself the concurrency boundary: a second concurrent payout request against
an already-exhausted balance fails immediately with `InsufficientBalance`
rather than racing toward a double payout. `admin_fail()` reverses the debit
(`credit_available` + an offsetting ledger entry); `admin_complete()` only
flips status/timestamps, since the money already left the balance at
request time.

**Idempotency and webhooks.** `payments.idempotency_key` is unique per
buyer — a retried `POST /buyer/orders/{id}/pay` with the same key
short-circuits to the existing payment instead of double-charging.
`payment_webhooks` enforces `unique(provider, event_id)` so a
provider's at-least-once delivery retries are absorbed harmlessly (still
acknowledged with `200`, since a `4xx`/`5xx` would make most real providers
retry forever). Every attempt, successful or not, is recorded in
`payment_attempts` (`attempt_number` unique per payment) — this is the audit
trail `GET /admin/payments/{id}/attempts` reads.

**The balance invariant.** For any order that has been paid,
`ReconciliationService.check_order_balance()` asserts
`sum(BUYER_PAYMENT) == sum(FARMER_EARNING) + sum(DRIVER_EARNING) +
sum(PLATFORM_COMMISSION)` across that order's `financial_transactions` rows
(tolerance `0.01`, since `round_money()` — `ROUND_HALF_UP` to two places —
is the one rounding rule used everywhere money is computed). A mismatch
raises `FinancialLedgerMismatchError` and is exactly what
`POST /admin/finance/reconcile/order/{order_id}` surfaces. See
`docs/business-logic.md` §13 for the money-flow formulas (including the
known double-commission-charge caveat in `checkout_service.py`'s buyer-side
total, which is *not* a ledger bug — the ledger accurately reflects what is
actually charged — but a separate, already-flagged Phase 7 pricing
question) and the full pending→available lifecycle diagram.

## 14. Admin panel, RBAC & platform management (Phase 11)

### 14.1 Two admin identities, one authorization outcome

Phase 11 adds a genuinely separate back-office identity — `admin_users`,
email+password, its own JWT type (`admin_access`/`admin_refresh`) — sitting
*alongside*, not replacing, the pre-existing `User(role=ADMIN)` +
phone/OTP path every `/admin/*` endpoint has used since Phase 4. Rewriting
auth on the ~10 already-shipped, already-tested admin routers (Phase 4-10)
was judged too risky for the value; instead, `core/dependencies.py::
get_current_admin_principal` accepts **either** token family and resolves
both to the same `AdminPrincipal(user, admin_user, permissions)`:

- An `admin_access` token → loads the linked `AdminUser` + its role's
  `permission_codes()` (from `role_permissions`) → real, granular
  enforcement.
- A legacy `access` token where `User.role == ADMIN` → `permissions=None`,
  which `require_permission()`/`require_admin_principal()` treat as
  unconditional full access — byte-for-byte the same behavior
  `require_role(UserRole.ADMIN)` always had. Every pre-Phase-11 admin
  account (including the seed admin) keeps working with zero code or
  behavior change on the routers it already used.

Both paths resolve to a real `User` row (`AdminPrincipal.user`), so every
existing `AdminAction`/`Payment`/order-transition write that expects a
`users.id`-backed actor keeps working regardless of which token issued the
call. `AdminUser.user_id` is a mandatory 1:1 FK to `users.id` for exactly
this reason.

### 14.2 RBAC data model

`admin_roles` (the 6 fixed `AdminRoleName` values: SUPER_ADMIN/ADMIN/
MODERATOR/FINANCE_MANAGER/LOGISTICS_MANAGER/SUPPORT_MANAGER) and
`permissions` (dotted `resource.action` codes, e.g. `"farmers.verify"`) are
joined many-to-many through `role_permissions` — real rows, not a
hardcoded mapping, so a future admin action could edit grants without a
migration (not built in this phase). All three tables are seeded once by
migration `d0f2a4b6c8e0`'s own data seed (`op.bulk_insert`, not app code) —
the exact same catalog and per-role grants defined in
`app/core/permissions.py` (kept in sync deliberately; the migration
duplicates rather than imports that module, since a migration must stay a
frozen snapshot independent of the module's future edits).

Every DB test that exercises admin RBAC reads these *real* seeded rows
(the test schema is built via a session-scoped `alembic upgrade head`, so
the seed data is present for the whole test session) rather than
fabricating a role's permission set per test — this is deliberate: it's
the only way a test can actually prove "MODERATOR cannot reach finance
endpoints" against the shipped grant, not an assumption about it.

### 14.3 Content moderation vs. listing visibility

`products.moderation_status` (admin-controlled) is intentionally a
separate column from `products.status` (farmer-controlled, Phase 6) rather
than folding PENDING/REJECTED/SUSPENDED into the existing DRAFT/ACTIVE/
OUT_OF_STOCK/INACTIVE state machine — the two concerns (is this product
appropriate to list at all vs. is it currently in stock/published) are
orthogonal, and collapsing them would have required touching Phase 6's
already-tested status transitions. `moderation_status` defaults to
APPROVED (both the Python model default and the migration's
`server_default`), so every product that existed before this phase stays
visible exactly as before until an admin actively moderates one. A product
needs `status == ACTIVE AND moderation_status == APPROVED` to appear in
any public marketplace query — see the filter added to
`ProductRepository.list_active`/`search`/`list_similar` and
`ProductSearchService.get_detail`.

### 14.4 Audit log vs. `admin_actions`

The pre-existing `admin_actions` table (Phase 4+, still written unchanged
by farmer/driver/buyer verification) is a simple `(admin_user_id, action,
entity_type, entity_id, description)` log. Phase 11's `audit_logs` is a
richer, separate table — `old_value`/`new_value` (jsonb before/after
snapshots), `ip_address`, `user_agent` — used by the *new* Phase 11
endpoints (settings changes, product moderation, user status, admin
account creation, order cancellation). The two were kept apart rather than
merging `admin_actions` into the new shape, again to avoid touching
already-shipped write paths. `audit_logs` is append-only by convention —
`AuditLogRepository` exposes no `update`/`delete`, mirroring the
`financial_transactions` immutability precedent from Phase 10 (§13).

### 14.5 Analytics: live queries + one daily rollup

`AnalyticsRepository` answers every `/admin/analytics/*` endpoint with
plain `GROUP BY`/`func.sum` queries against the existing operational
tables (`orders`, `financial_transactions`, `driver_assignments`, ...) —
no separate warehouse, per spec §69's explicit MVP scope. `daily_analytics`
is an *additive* optimization on top: one pre-aggregated row per day,
written once a day by `jobs.daily_analytics_job`, upserted by its `date`
primary key (idempotent, safe to re-run). Nothing in this phase's live
endpoints actually reads `daily_analytics` yet — it exists as the
architecture seam a future "chart the last 2 years" view would read from
instead of re-scanning raw tables, consistent with how `docs/business-
logic.md` §12.5's map/ETA seams were built ahead of Phase 11's own use.

### 14.6 GMV: two honestly different definitions, on purpose

Phase 10's `FinanceDashboardService.dashboard()` (§13) computes `gmv =
buyer_payment_total - refund_total` — documented there as "total
transaction value," a deliberate simplification. Phase 11's
`AnalyticsService.sales()` computes GMV per spec §37's literal formula
("successful order product subtotal," refund-adjusted, delivery fee
excluded) — `sum(Order.subtotal) WHERE status == COMPLETED, minus refunds
in the window`. These are genuinely different numbers for the same
period, and neither was changed to match the other — the Phase 10
dashboard is left exactly as shipped (avoiding a behavior change to
already-tested code), and the new analytics endpoint follows this phase's
own spec precisely. Both are internally consistent and separately correct
for what they each claim to measure; an admin comparing the two dashboards
side by side should expect them to disagree; this is documented, not a bug.

### 14.7 Driver utilization: an approximation, stated plainly

Spec §39's formula (`active delivery time / available time`) needs a
continuous online/offline presence log to compute the true denominator —
this project has no such log (a driver's `status` changes are not
timestamped as a history, only the current value). `AnalyticsService.
_driver_utilization()` approximates: numerator = sum of
`(completed_at - assigned_at)` across assignments completed in the
window (`AnalyticsRepository.total_active_delivery_seconds`); denominator
= (online + busy driver count) × window duration. This treats "assigned to
a job" as "active" and a live driver-status snapshot as a stand-in for
continuous presence — a real approximation, not the literal spec formula,
documented here and in the service's own docstring rather than presented
as more precise than it is (spec §79 rules out building a full presence-
tracking layer for this MVP).

## 15. Marketplace, search, cart & checkout engine (Phase 12)

### 15.1 No `checkout_sessions` table — the OrderGroup already is one

Phase 12's spec lists `checkout_sessions` among the tables to add, and
`POST /checkout` / `GET /checkout/{id}` / `POST /checkout/{id}/confirm` as
the checkout API shape. This project deliberately does **not** add a
separate `checkout_sessions` table. Since Phase 7, `POST /buyer/checkout`
already does exactly what a "create session" step should — validates the
cart, locks stock, prices everything, and creates an `OrderGroup` sitting in
`PENDING` — and paying (`POST /buyer/orders/{id}/pay`, unchanged since
Phase 7/10) is exactly the "confirm" step. An `OrderGroup` in `PENDING`
*is* the pending checkout; building a second, parallel table to represent
the same state would mean two sources of truth for "what is this buyer
about to pay for," with no real behavioral gain. `app/api/v1/checkout.py`
(new) exposes the literal `/checkout` paths the spec names, as thin
aliases delegating to the same `CheckoutService`/`PaymentService` methods
`/buyer/checkout` and `/buyer/order-groups/{id}/pay` already use — one
implementation, two URL surfaces, matching the "bitta umumiy payment"
framing (§15.4 below) rather than inventing a redundant abstraction.

### 15.2 Stock reservation: `StockReservation`

`available_quantity` is decremented at checkout time exactly as it was
before this phase (Phase 7 spec §13) — that decrement *is* the reservation.
What's new is `stock_reservations`, one row per order item, recording that
hold explicitly: `status` starts `RESERVED` with `expires_at = now() +
STOCK_RESERVATION_MINUTES` (15 by default). `PaymentService._mark_paid_
side_effects()` flips it to `SOLD` (no quantity change — it was already
taken). `OrderService._restock()` (already-existing cancellation path)
now also flips it to `RELEASED` alongside its existing quantity-increment,
so a cancelled order's rows read consistently even though nothing new
happens to the stock. The only genuinely new *behavior* is
`app/workers/stock_reservation_worker.py::release_expired_reservations()`
— a periodic sweep (every 2 minutes, `jobs.stock_reservation_release`)
that finds `RESERVED` rows past `expires_at` and puts the quantity back for
any order whose payment never came. Per spec §43, only the *stock* is
released — the order itself is left exactly where it is (still `PENDING`),
since a stale unpaid order isn't this worker's job to clean up.

### 15.3 Per-product reviews vs. person ratings — two separate systems

`product_reviews` (new) is deliberately not a rename or extension of
`ratings` (Phase 8). `ratings` rates a *person* (farmer or driver) for an
*order* — one row per `(order_id, from_user_id, to_user_id)`. `product_
reviews` rates a *product* for a specific *order item* — one row per
`order_item_id` (unique constraint), with its own `images` (JSONB) field
`ratings` never had. A buyer can leave both: a person rating for the
farmer, and a product review for each item they bought from them, and
they measure different things (was the farmer good to deal with vs. was
this specific tomato good). `products.average_rating`/`review_count` are
denormalized, recomputed by `ProductReviewService._recompute_aggregate()`
on every write (not incrementally maintained, to avoid float-drift bugs) —
this is a separate number from `FarmerProfile.rating` (Phase 4/8), and the
product detail response returns both without conflating them.

### 15.4 One buyer-facing payment, still N ledger-separate orders

Spec §22/§68 ask for "bitta umumiy payment" (one combined payment) for a
multi-farmer checkout while keeping "order/delivery/farmer earning
alohida accountingga ega" (separate accounting) internally. Rather than
restructuring `Payment` to optionally belong to an `OrderGroup` instead of
a single `Order` (a materially bigger, riskier change touching Phase 10's
ledger invariants), `PaymentService.pay_group()` loops `pay()` across every
unpaid order in the group in one buyer-facing call — still one real
`Payment` row, one set of ledger legs, one wallet credit per farmer, exactly
as before. The "one payment" promise is kept at the UX/API layer
(`POST /buyer/order-groups/{id}/pay`, aliased at `POST /checkout/{id}/
confirm`), not by merging the underlying financial model.

### 15.5 Pickup confirmation code — `orders.pickup_code_*`

Phase 8's delivery code (`delivery_requests.delivery_code_hash`) only
covers `AGROSOTIB_DRIVER` drop-off confirmation. `DeliveryMethod.PICKUP`
orders have no `DeliveryRequest` at all, so the pickup code lives directly
on `Order` (`pickup_code_hash`/`pickup_code_expires_at`/
`pickup_code_attempts`) — same SHA-256-hash-only, attempt-limited pattern
as the driver code, generated in `OrderService.mark_ready()` and verified
in the new `OrderService.complete_pickup()`, which transitions
`READY_FOR_PICKUP → COMPLETED` directly (the state graph already had this
edge, from Phase 7, unused until now) — reaching `COMPLETED` triggers the
farmer payout release generically via `OrderStatusService.transition()`,
with no pickup-specific ledger code needed.

### 15.6 Search ranking and suggestions reuse the existing tsvector

No new search infrastructure — `ProductRepository.search()` (Phase 6,
unchanged in shape) gains a `farmer_id` filter and, when a free-text `q` is
present and the caller hasn't picked an explicit sort, a relevance
ordering: exact name match, then name-starts-with, then name-contains,
then category match, then `ts_rank` against the same generated
`search_vector` column Phase 6 already built, as tiers via a SQL `CASE`
expression (spec §5's literal priority list). `ProductRepository.suggest()`
is a small prefix-preferring `ILIKE` query for the autocomplete endpoint —
no separate suggestion index, since the marketplace's product count doesn't
warrant one yet (spec §82 rules out Elasticsearch/OpenSearch for this
phase).

## 16. Driver marketplace & smart dispatch engine (Phase 13)

Phase 13's spec is a near-total re-description of the driver/dispatch
engine Phase 8 already shipped and Phase 9-11 already hardened
(realtime events, SLA warnings, admin reassignment). A survey pass before
writing any code (mirroring the Phase 12 methodology, see §15) found most
of the spec already implemented; this section documents both the
genuinely new pieces and the deliberate non-changes.

### 16.1 `DriverStatus` is not restructured — ONLINE is AVAILABLE

The spec describes a 5-state driver status model (OFFLINE/ONLINE/BUSY/
ON_DELIVERY/SUSPENDED). The existing `DriverStatus` enum only has
`OFFLINE`/`AVAILABLE`/`BUSY`/`ON_DELIVERY` (`ON_DELIVERY` reserved/unused
since Phase 8 — only `BUSY` is ever set operationally), and "suspended"
already lives independently as `driver_profiles.admin_status`
(`DriverAdminStatus`, Phase 11 spec §14) rather than in the operational
state machine — an admin suspension and a driver's live availability are
deliberately orthogonal facts. Rather than merging these into a wider
enum (a materially bigger, riskier change touching every place
`DriverStatus` is read), this phase keeps the existing two-enum split and
adds two convenience endpoints, `POST /driver/status/online` and
`POST /driver/status/offline`, as thin wrappers over the pre-existing
`POST /driver/status` toggle. **ONLINE, wherever the spec names it, means
`DriverStatus.AVAILABLE`.**

New this phase: going `AVAILABLE` now also requires at least one active,
document-valid vehicle (spec §86) — checked in `DriverService.set_status()`
the same way `DriverOfferService.accept()` already checked it at
offer-accept time, just earlier, so a driver without a usable vehicle
finds out the moment they try to go online rather than only when an
offer they can't actually take arrives.

### 16.2 Reject-cooldown — the genuinely new dispatch exclusion

`DriverOfferRepository.already_offered_driver_ids()` already permanently
excludes a driver from re-offers on the *same* delivery request,
regardless of outcome (accept/reject/expire) — that part of spec §22-28
needed no changes. What was genuinely missing: a *cross-request*,
time-bounded cooldown, so a driver who just rejected one job doesn't
immediately get offered a *different* nearby one either. `driver_cooldowns`
(new table, §3) plus `DriverCooldownRepository.list_active_driver_ids()`
gives `DriverMatchingService.find_and_offer()` a second exclusion set,
unioned with the existing one. `DriverOfferService.reject()` writes a row
with `expires_at = now() + driver_reject_cooldown_seconds` (default 300s)
before triggering the immediate-retry search.

A "recent offer count" fairness scoring term (spec §27, `_score()`'s
`fairness_score`) was added the same way — `driver_ranking_weight_fairness`
defaults to **0.0**, so it's a no-op unless explicitly configured; when
non-zero, `count_recent_offers()` is only queried per candidate (an extra
DB round trip each) if the weight is actually non-zero, avoiding wasted
queries with the feature off.

### 16.3 Offer batching was already adequate — no rework

The spec describes "batch, wait, next batch, then expand radius"
dispatch. `driver_offers_batch_size` (top-N ranked candidates per round)
combined with the already-offered exclusion and
`DriverOfferService._maybe_retry_search()` (an empty SENT batch on a still-
`SEARCHING` request immediately re-runs matching, which — because the
prior batch is now excluded — naturally reaches the next radius tier or
the next-best candidates) already implements this shape exactly. Radius
expansion (`driver_search_radii`, comma-separated km tiers) was likewise
already config-driven from Phase 8. Neither needed changes — confirmed via
survey and left alone.

### 16.4 Driver earning shown before accept — no hidden price

Spec §33-35 requires the driver see their own cut, not the full delivery
price, before accepting. `DriverOffer.driver_earning`/
`estimated_arrival_minutes` (new columns, §3) are computed once at
offer-creation time in `DriverMatchingService.find_and_offer()`, using the
*same* `driver_payout_split()` function `OrderStatusService`/
`CommissionService` use to compute the real payout at delivery completion.
Because both call sites derive from the same formula and the same locked
`delivery_requests.total_price`, the pre-accept number shown to the driver
can never diverge from what they're actually paid — "no hidden price" by
construction, not by convention. `offered_price` (the full delivery fee,
pre-existing) is kept unchanged for anything that still needs the total.

### 16.5 Delivery chat — buyer↔driver, participant-only, read-only after done

Completely new (`delivery_messages`, `DeliveryChatService`,
`app/api/v1/delivery_chat.py`). Participant resolution reuses the exact
"who can see this delivery" rule the rest of the codebase already uses for
buyer tracking and WebSocket channel authorization —
`DriverAssignmentRepository.get_active_by_delivery_request()` (the
assignment with `cancelled_at IS NULL`), so a driver who was reassigned
away loses chat access the same instant they lose tracking visibility.
Messaging is blocked once the delivery reaches a terminal status
(DELIVERED/CANCELLED/FAILED, spec's read-only-after-completion rule).
Realtime push goes out on the pre-existing `delivery:{id}` WebSocket
channel via a new `EventService.emit_delivery_event()` — no outbox row,
since the message itself is already the durable record (unlike
`NEW_DRIVER_JOB`, which only ever existed as a push). The pre-existing but
never-wired `ENABLE_CHAT` feature flag (seeded in Phase 11) is
deliberately *not* wired to gate this feature, for consistency with the
rest of `platform_settings`/`feature_flags` being a view/override layer
that doesn't read back into live behavior (see §14.5-14.6's framing,
`SettingsService`'s own docstring).

### 16.6 No-driver-found is now a real, resolvable state

Two real, confirmed gaps: `DeliveryRequestStatus` had no terminal failure
state (a search that exhausted `driver_search_max_attempts` just stayed
`SEARCHING` forever), and `OrderStatus.DRIVER_SEARCHING` had no edge to
`CANCELLED` in the transition graph at all — a buyer literally could not
cancel an order stuck in endless driver search. Fixed by: adding
`DeliveryRequestStatus.FAILED`; a new `release_stale_delivery_job`
(`app/workers/stale_delivery_worker.py`, every 5 minutes) that marks an
exhausted, stale search `FAILED` and notifies the buyer
(`NO_DRIVER_AVAILABLE`) without touching the order's own status; widening
`OrderStatusService.TRANSITIONS[DRIVER_SEARCHING]` to allow `CANCELLED`
(the buyer-facing gate — "only if the search actually failed" — lives in
`OrderService._delivery_search_failed()`, not the state graph itself, so
the graph edge stays a generic possibility rather than encoding business
rules); and a new `OrderService.retry_driver_search()` so the buyer isn't
forced to cancel — it resets the request to `SEARCHING` with a clean
`search_attempts` counter and immediately kicks off a fresh matching
round. `_CANCELLABLE_AFTER_PAYMENT` was widened to include
`DRIVER_SEARCHING` too, so the wallet-reversal accounting on cancellation
stays correct (a paid order reaching `DRIVER_SEARCHING` already had its
farmer pending-earning credited at payment time).

### 16.7 Complaints: scaffolding for two phases, wired up in this one

`Complaint`/`ComplaintStatus`/`schemas/complaint.py` existed since an
early phase — model, enum, and schema all present — but zero service,
zero repository, and zero real API endpoint ever used them; this is the
first working implementation. Along the way, a latent IDOR shape in the
pre-existing `ComplaintCreate` schema (which accepts raw
`created_by_user_id`/`against_user_id` from client input) was avoided
rather than fixed in place: the new buyer-facing route uses a new
`DriverComplaintCreate` schema instead (order id + category + optional
description only), with both user ids resolved server-side
(`ComplaintService.file_driver_complaint()` — the buyer is always the
caller, the driver is always whoever is/was assigned via
`DeliveryRequestRepository.get_by_order()` +
`get_active_by_delivery_request()`). The old `ComplaintCreate` is left in
place, unwired, for whatever future admin-side flexibility might want it,
but never reachable from a buyer request. Admin complaint endpoints
(`/admin/complaints`) reuse the existing `support.read`/`support.manage`
RBAC permissions rather than adding a new permission code, avoiding a
touch to Phase 11's frozen migration seed data for one feature.

### 16.8 Idempotency on accept — the only place it was missing

Every other money/state-changing endpoint in this codebase already has an
idempotency story (checkout's `Idempotency-Key`, Phase 10's payment
`idempotency_key`) except offer accept, which relied purely on the
row-lock race guard (§7's "lock, then re-check status" pattern) — correct
for *concurrent* double-accepts, but a *retried* request after the
driver's own already-succeeded accept would hit `DeliveryAlreadyAssignedError`
instead of getting their assignment back. `DriverAssignment.idempotency_key`
(optional `Idempotency-Key` header) plus
`DriverAssignmentRepository.get_by_idempotency_key()` checked first in
`DriverOfferService.accept()` closes that gap without touching the
row-lock logic at all.

### 16.9 What else was surveyed and left alone

`RoutingProvider`'s `get_route()` already covers what the spec calls
`calculate_route()` — same behavior, different name, not renamed to avoid
a no-op diff across every caller. `DriverEarningsService`/
`driver_payout_split()`/`driver_payout_percentage` (Phase 10) already
implement the 85%-driver/15%-platform split config-driven; only the
*visibility* gap (§16.4) was real. Person-level driver ratings are fully
covered by Phase 8's `ratings` table/`RatingService` — nothing to add.
Redis GEO-based matching (spec's "architecture keyinchalik Redis GEO bilan
scale qilishga tayyor bo'lsin") is still deliberately deferred — PostGIS
(`DriverProfileRepository.find_eligible_nearby`) remains sufficient at
current scale, and `LocationService`'s Redis cache key
(`driver:location:{id}`) is already the seam a future GEO migration would
read/write instead. Surge/dynamic pricing (spec §36-37) got two new
`platform_settings` catalog keys (`SURGE_ENABLED`, `SURGE_MULTIPLIER_MAX`)
that are admin-visible but not read back into any live pricing
calculation — same "view/override layer" non-goal as the rest of that
catalog (§14.5-14.6), OFF by default per spec. Masked-calling
(spec's phone-privacy architecture note) was not built — the spec itself
scopes it as "MVP: oddiy contact action," and no contact-reveal action
exists yet for either role to mask, so there was nothing concrete to wrap.
Driver trust-score/penalty (spec: "optional, dispatch rankingda") stays
unbuilt too — `driver_ranking_weight_fairness`'s default-off pattern is
the only ranking lever this phase adds, and a full trust-score system
would be new scoring inputs beyond what any spec section made concrete
enough to implement without inventing the rules.

## 17. Communication, chat, notifications & support (Phase 14)

Phase 14's spec names four chat surfaces (BUYER_FARMER/BUYER_DRIVER/
FARMER_DRIVER/SUPPORT) as instances of one concept. Two of those four
already existed as separate, narrower tables: `delivery_messages`
(buyer↔driver only, Phase 13) and `support_ticket_messages`
(support only, Phase 11). Rather than adding a third, parallel chat table
for the two genuinely-new surfaces (BUYER_FARMER/FARMER_DRIVER), this
phase retired both existing ones and replaced all four with a single
generic `conversations`/`conversation_participants`/`messages` system
(§3) — the spec's own framing made two semantically-overlapping chat
tables sitting alongside a third, newer one an architecture smell rather
than a pragmatic shortcut. `DeliveryChat.tsx` (frontend) is now one
component reused for all three non-support conversation types; the admin
support UI renders `messages` rows the same way every other conversation
does.

### 17.1 No `message_read_status` table

The spec names a per-message-per-reader read-receipt table. It wasn't
built. Every conversation type in this app has at most two concurrently
active participants — even SUPPORT, where at any moment there's exactly
one filing user and exactly one admin currently assigned to the ticket
(§17.5 covers reassignment). With ≤2 active participants,
`conversation_participants.last_read_at` alone fully determines every
message's read status: `message.created_at <= participant.last_read_at`
⇒ that participant has read it. `MessageService.message_status()`/
`to_read()` compute SENT/DELIVERED/READ live at read time from this one
timestamp rather than maintaining a second table that would just be
redundant bookkeeping — the same "don't add a table that duplicates a
fact already derivable" call as Phase 12's `checkout_sessions` non-table.

### 17.2 Conversation writability is computed, not stored

"Read-only after order completion" (spec §15) is not a state machine
transition hooked into `OrderStatusService`. `ConversationService.
is_writable()` checks `conversation.status == ACTIVE` and, if `order_id`
is set, that the linked order's status isn't `COMPLETED`/`CANCELLED` —
a pure read-time computation over the order it's already looking up,
deliberately kept out of the order state machine entirely so Phase 8's
carefully-scoped `TRANSITIONS` graph doesn't grow a dependency on the
chat subsystem.

### 17.3 Block override for live orders

`user_blocks` (§3) is enforced both directions in
`MessageService._assert_not_blocked()`, EXCEPT when the conversation is
tied to an order that isn't yet `COMPLETED`/`CANCELLED` — a block can't
be used to sever the only communication channel for a still-active
transaction. The check is skipped entirely in that case, not merely
overridden per-message, so a live order's chat behaves exactly as if no
block existed until the order reaches a terminal state.

### 17.4 Notification preferences — two layers, and templates are not a retrofit

The pre-existing `NotificationPreference` (Phase 9 — one row per user,
five boolean channel toggles: in-app/push/SMS/email/Telegram) is
untouched and remains the global default layer. `notification_type_
preferences` (§3, new) adds a per-type override on top: each of its four
channel columns is nullable, and `NotificationService.is_channel_enabled
(user_id, type, channel)` resolves in this order — a fixed set of
critical types (`PAYMENT_SUCCESS`/`PAYMENT_FAILED`/`REFUND_COMPLETED`/
`SECURITY_ALERT`) are always enabled regardless of preference; else the
per-type override wins if it's non-null; else it falls back to the
global toggle. `CriticalNotificationTypeError` is raised if a caller
tries to disable a critical type at either layer.

`notification_templates` (§3) exists so the handful of new Phase 14
notification types can be localized and rendered safely
(`render_template()`'s `{{var}}` substitution leaves unresolved
placeholders literal rather than evaluating them). It was seeded for
exactly 4 types — `NEW_CHAT_MESSAGE`/`SUPPORT_REPLY`/
`SYSTEM_ANNOUNCEMENT`/`SECURITY_ALERT` — UZ only. The ~30 pre-existing
notification call sites across Phases 8-13 still construct their title/
body as hardcoded Uzbek strings; retrofitting all of them onto the
template system was out of scope for this phase (large blast radius,
no functional gap it closes) and is left as a deliberate non-goal.

### 17.5 Support tickets are now conversations, with an isolated notes side-channel

`SupportTicket` gained `ticket_number` (`TKT-{uuid4().hex[:10].upper()}`,
unique, human-referenceable), `conversation_id` (unique FK), `sla_due_at`,
`escalated_at`. `SupportService.create()` creates a `type=SUPPORT`
`Conversation`, adds the filer as a participant, and writes a
`MessageType.SYSTEM` acknowledgement message (via `MessageService.
send_system_message()`, which bypasses the participant/rate-limit/block
checks a real user message would go through, since it's server-
generated) containing the new ticket number. Admin replies and further
user messages both flow through `MessageService.send()` on that same
conversation — support is no longer a structurally distinct chat
mechanism, just a `Conversation` with `type=SUPPORT` and an admin
participant.

Ticket reassignment reuses the exact participant-swap pattern
`ConversationService._sync_driver_participant()` established in Phase 13
for reassigned drivers: `SupportService._ensure_admin_participant()`
deletes any stale admin participant row and adds the newly-assigned
admin, so a ticket handed to a different admin doesn't leave the old one
with lingering chat access. `sla_due_at` is computed from
`support_sla_{priority}_minutes` at creation and re-baselined (not
accumulated) whenever `admin_set_priority()` changes the priority;
`check_support_sla()` (new worker, `support_sla_worker.py`, 300s beat)
escalates one priority tier at a time (LOW→NORMAL→HIGH→URGENT, URGENT
stays URGENT) for anything overdue and unescalated, notifying active
admins. `admin_set_status()` to RESOLVED/CLOSED also closes the
underlying conversation.

Internal notes (`support_ticket_notes`, §3) are a wholly separate table,
model, repository, schema, and endpoint set — never a boolean flag on
`messages` — so a future query bug in the message-listing path can never
accidentally serialize an internal note into a response a ticket's own
user can see. This is a structural guarantee, not a policy one enforced
only by remembering to filter.

### 17.6 Attachments: signed URLs, not a static mount

`message_attachments` (§3) reuses `ProductImageService`'s exact
validation (allowed JPEG/PNG/WEBP content types, magic-byte sniffing)
but stores files under a directory that is never statically mounted.
They're served exclusively through `GET /api/v1/attachments/{id}?
expires=&sig=`, where `sig` is an HMAC-SHA256 signature
(`sign_attachment_url`/`verify_attachment_signature`, keyed on
`settings.jwt_secret_key`) over the attachment id and expiry. The
endpoint itself carries no auth dependency — deliberately, since a plain
`<img src>` can't send an `Authorization` header — because the signature
*is* the access control, scoped to one attachment and expiring shortly
after issuance.

### 17.7 Password reset is AdminUser-only

The spec's `/auth/password/reset-*` flow assumes the account it targets
has a password. Regular marketplace `User` rows never have one — auth
has been phone+OTP-only since Phase 3, confirmed by survey before writing
any of this phase's auth code. Rather than forcing a password field onto
users who never had one, or silently skipping the spec section, password
reset was built only for `AdminUser`, under `/admin/auth/password/
reset-request`/`reset-confirm`, using the new generic `email_tokens`
table (`purpose=PASSWORD_RESET`). The same table (`purpose=
EMAIL_VERIFICATION`) also backs the new optional email-verification flow
for regular users (`users.email`/`is_email_verified`, §3) — email on a
`User` row is only ever used for notification delivery, never as a login
credential.

OTP itself (still the only real authentication factor for regular users)
was namespaced by a new `OtpUseCase` enum (LOGIN/PHONE_VERIFICATION/
PASSWORD_RESET/PHONE_CHANGE/DELIVERY_CONFIRMATION) — Redis keys moved
from `otp:{phone}` to `otp:{use_case}:{phone}`, so a PHONE_CHANGE OTP and
a concurrent LOGIN OTP for the same phone number can't collide.
PASSWORD_RESET and DELIVERY_CONFIRMATION are reserved values with no
producing code path (password reset is token-based per above; delivery
proof-of-delivery deliberately keeps its existing Phase 8/13 hashed-code
mechanism unchanged) — same "declared but intentionally unused" idiom as
`DriverStatus.ON_DELIVERY` (§16.1).

### 17.8 Presence and typing indicators are Redis/WebSocket-only

Online status (`presence:{user_id}`, 60s TTL) and typing indicators
(`typing.start`/`typing.stop` WS actions) are never written to Postgres
— both are inherently transient, and persisting them would just be
write load with no durable value. Presence is refreshed on every WS
frame and cleared on clean disconnect, with the TTL as the fallback for
unclean ones. Both are broadcast only to `conversation:{id}` channels the
subscribing user is actually a participant of
(`ConversationParticipantRepository.list_conversation_ids_for_user()`),
matching the same participant-scoped authorization the WebSocket layer
already enforces for delivery-tracking channels (Phase 8/13).

### 17.9 Announcements: an idempotent scheduled sweep

`announcements` (§3) fans out to every active user of one or more roles
via `NotificationService.send_to_user()` (so individual preferences from
§17.4 still apply per recipient). `AnnouncementService.send_due()` is
gated purely on `sent_at IS NULL` — the new 60s Celery beat job
(`scheduled-notification`) calls it on every tick, and a re-run after a
successful send is a no-op because `sent_at` is already set. No separate
"already sent" tracking table was needed for this reason.

## 18. Analytics, BI & Business Intelligence (Phase 15)

MVP architecture is plain PostgreSQL aggregation (spec §1 explicitly defers
ClickHouse/BigQuery/Snowflake to a later phase) — every new table in this
phase is a normal, indexed Postgres table, not a separate analytics
database. Fourteen new tables (§3); the largest single-phase schema
addition so far.

### 18.1 The raw event stream — separate from `outbox_events`/`order_events`

`analytics_events` is genuinely new: neither `OutboxEvent` (Phase 9 —
realtime fan-out, retried, short-lived, `resolved_at`-cleaned) nor
`OrderEvent` (per-order audit log only) is a general "any actor did X to
any entity" stream spanning users, drivers, farmers, products, and
payments. `AnalyticsEventService.track()` writes in the same transaction
as the domain action it records — no outbox indirection, no delivery
guarantee beyond "committed or rolled back together" — and is idempotent
on a caller-supplied `event_id` via a SAVEPOINT (`begin_nested`) around
the insert, so a duplicate call embedded deep inside another service's
transaction can't poison that caller's unrelated pending writes. All 25
spec-named event types (§2) are wired at their real call sites across 9
existing services (auth, farmer/driver registration and verification,
product, checkout, order status, driver matching/offer/delivery,
payment, refund) — not a subset, not a stub.

**PII rule (spec §86-87):** `metadata` never carries a password, OTP,
payment credential, or chat message body — every call site passes only
ids, enum values, counts, and amounts. This is a code-review discipline
the service cannot enforce mechanically, so it's stated here as the rule
future call sites must keep following.

### 18.2 Driver sessions — a genuine gap closed

Before this phase, `DriverService.set_status()` only ever flipped
`DriverProfile.status` — no online/offline duration was ever recorded.
`DriverSessionService.open()`/`close()`, called from that same method on
every AVAILABLE↔OFFLINE transition, now give `driver_sessions` real
"online hours" (spec §14) and a true utilization formula (active
delivery time / online time, spec §15) instead of the Phase 11
`AnalyticsService._driver_utilization()` window-based approximation
(which is left unchanged — a live-dashboard estimate, not a driver's own
per-day figure).

### 18.3 Financial reconciliation — two tables, on purpose

`daily_analytics` (Phase 11, order-derived: `SUM(orders.total_amount)
WHERE status=COMPLETED`) and the new `financial_daily_metrics`
(ledger-derived: `FinancialTransaction` sums by type/leg, same formula
`ReportService.financial_report()` already used) are deliberately kept
as two separate tables rather than merged or reconciled in place — that
separation is what makes a real diff possible. `jobs.financial_
reconciliation` (daily) computes both for the previous day, writes the
ledger-derived figures plus `reconciliation_diff`/`reconciled` into
`financial_daily_metrics`, and fires a CRITICAL `AnalyticsAlert` (spec
§52, critical test §102) when the diff exceeds `reconciliation_tolerance_
uzs` — a few tiyin of rounding drift across many rows is expected, a real
divergence is not. This is the answer to a pre-existing fact this
project's own Phase 15 survey surfaced: `AnalyticsService.sales()`,
`FinanceDashboardService`, and `ReportService.financial_report()` already
computed GMV/revenue three (arguably four) independent ways before this
phase, with no reconciliation between them. Rather than picking one and
deleting the others (a large, risky refactor touching Phase 10/11 code
this phase didn't need to touch), Phase 15 adds a fourth, ledger-based
figure specifically *to monitor the other two* — turning an implicit,
undetected-drift risk into an explicit, alerted, historically-recorded
one.

### 18.4 Region resolution — a pragmatic text heuristic, not geocoding

No polygon boundary data exists for Uzbekistan's regions, and none was
built — `RegionResolver.resolve()` matches an `Address`'s `city`/
`district` free text against `Region.name`/`aliases` (a lowercased,
comma-separated alias list), called at both address-creation sites
(`AddressService.create()`, `FarmService._create_inline_address()`). No
match leaves `Address.region_id` NULL — the "unresolved" fact is kept,
not silently coerced to a default — while aggregation queries
(`region_breakdown()`, `driver_supply_by_region()`) fall back to the
seeded `UNK` sentinel region so a region-grouped report never has to
special-case NULL. Region grouping for orders/GMV/farmers uses the
order's `pickup_address_id` (the farm's location — always set, unlike
`delivery_address_id`, which is NULL for PICKUP-method orders); driver
counts per region are "distinct drivers who completed a delivery whose
order's pickup address resolved to that region" (an activity-based
proxy, since `DriverProfile` has no fixed home address, only a live
`current_location`); live driver *supply* per region (spec §28-30) uses
a bounded `ST_DWithin` check against that region's known addresses
instead, since "available drivers right now" is inherently a live fact,
not a historical one.

### 18.5 Analytics alerts and the `acknowledged_by_admin_id` FK choice

`AnalyticsAlertRule.metric` is a free string resolved against a fixed
Python dict (`AnalyticsAlertService._METRICS`) — deliberately not an
enum, mirroring `OutboxEvent.event_type`'s precedent, so a new metric
can be added without a migration. `AnalyticsAlert.acknowledged_by_
admin_id` references `users.id`, not `admin_users.id` — this follows the
`AdminAction.admin_user_id` convention (Phase 11), since every route
that touches this table is gated by `require_permission()`, which
resolves to a plain `User`, never an `AdminUser`. (`ScheduledReport.
admin_id` follows the same convention for the same reason —
`report_exports.admin_id`'s `admin_users.id` FK, by contrast, exists
because that table's own endpoints are `AdminPrincipal`-gated and
already have an `AdminUser` in hand; two different admin-identity
conventions coexist in this schema depending on which auth dependency a
given router actually uses.)

### 18.6 Reports, scheduling, and streaming exports

Six new aggregate report types (`sales_report`/`delivery_report`/
`driver_report`/`farmer_report`/`financial_report`/`region_report`) sit
alongside the six existing Phase 11 raw-row types (`orders`/`payments`/
`transactions`/`payouts`/`deliveries`/`users`) in `ReportService` — the
new ones are inherently small (a handful of summary rows from
`AnalyticsService`), so they don't need the streaming treatment the raw
types do. Those raw types were rewritten this phase: `_iter_raw_rows()`
is a generator that pages through the source repository
`export_chunk_size` rows at a time rather than one big `list_paginated`
call, and `_write_xlsx()` now uses openpyxl's `write_only=True` streaming
writer — together these keep memory flat regardless of dataset size
(spec §98, critical test §106), a genuine behavior change from the
Phase 11 version. PDF export (`_write_pdf`, reportlab) renders a summary
document (title/date-range/table, capped at 1000 rows for a raw-row type
requested as PDF — a data dump isn't what a PDF is for). `ScheduledReport`
reuses the exact idempotent-sweep shape `Announcement.send_due()`
established in Phase 14: `jobs.scheduled_report_check` polls
`next_run_at <= now()`, creates a normal `ReportExport` row + enqueues
the existing `jobs.report_export` job for it (so a scheduled report is
indistinguishable, downstream, from one an admin requested by hand), and
advances `next_run_at` by the configured frequency so a re-run never
double-fires the same schedule.

### 18.7 Cancellation and payment-failure taxonomies — computed, not stored

Spec §11's `BUYER_CANCELLED`/`FARMER_CANCELLED`/`DRIVER_CANCELLED`/
`NO_DRIVER`/`PAYMENT_FAILED`/`SYSTEM_CANCELLED`/`OTHER` bucket and §48's
`INSUFFICIENT_FUNDS`/`BANK_ERROR`/`TIMEOUT`/`CANCELLED`/`PROVIDER_ERROR`/
`UNKNOWN` bucket are both pure functions over existing data
(`normalize_order_cancellation_reason()`/`normalize_driver_cancellation_
reason()` in `analytics_service.py`, `classify_payment_failure()` in
`payment_failure_classifier.py`) — neither is a stored column. The
existing `CancellationReason`/`DriverCancellationReason` enums (Phases
7/8) remain the operational source of truth for *why* something was
cancelled; the normalized taxonomy is a reporting-time *who/what*
regrouping on top, computed at query time in
`AnalyticsService.cancellation_breakdown()`. Payment failure
classification is a best-effort keyword match over `PaymentAttempt.
error_code` (free text — `MockPaymentProvider` never emitted a
structured reason, and retrofitting one onto a mock provider was out of
scope).

### 18.8 Timezone — Tashkent-local for everything new, UTC-day left alone

`app/utils/timezone.py` (`tashkent_now()`/`tashkent_today()`/
`tashkent_day_bounds()`/`to_tashkent_date()`) is used by every genuinely
new Phase 15 aggregation — `jobs.daily_entity_metrics`, `jobs.
hourly_metrics`, peak-hours/peak-days queries (`func.timezone(...)` in
the repository), and the driver-session online-seconds window. All
storage remains UTC (`DateTime(timezone=True)`, unchanged) — only the
*bucketing into a calendar day/hour* is Tashkent-local, satisfying
critical test §105 (an order at 23:59 Asia/Tashkent must land on that
Tashkent calendar day). The pre-existing Phase 11 `daily_analytics_
worker` and `DriverEarningsService.today_earnings()`/`earnings()` are
deliberately left on their established UTC-day convention — changing
them wasn't needed for the acceptance criteria and would have risked an
existing, working, tested code path for no functional gain; a NEW
ledger-based `DriverEarningsService.earnings_by_period()` method was
added alongside them instead of rewriting in place (critical test §103:
"Earnings: ledger bilan bir xil" only requires the new method to match
the ledger, not that the legacy dashboard figure be replaced).

### 18.9 What else was surveyed and left alone

Real email/SMS notification providers remain mock, per the spec's own
"MVP: mock" instruction (§66-ish equivalent, consistent with Phase 14's
same non-goal) — nothing in this phase's alert/scheduled-report delivery
required a real provider to exist. Load testing at the spec's literal
scale (100k users, 10k concurrent WebSocket connections) was not
executed — no live infrastructure exists in this sandbox to generate
that load against; only the architecture/observability hooks (structured
job tracking via `track_job`, the `background_jobs` table, Celery beat
cadences chosen with realistic-but-unverified headroom) were built.
Redis caching of dashboard queries (spec §82-84) was not implemented
this phase — every admin analytics endpoint still hits Postgres live on
every request; the tables/indexes this phase adds are what a future
caching layer would sit in front of, but wiring the cache itself (and
its invalidation hooks into every order/payment/delivery completion
point) was judged a separable, lower-priority piece of "BI dashboards
that are provably correct first, provably fast second" — flagged
explicitly rather than silently skipped.

## 19. Smart Dispatch & Dynamic Pricing Engine (Phase 16)

Four new tables, four new `delivery_requests` columns, one new
`driver_offers` column, two new `driver_assignments` columns, and two
enum widenings — smaller than Phase 15's schema footprint because most
of the dispatch/pricing infrastructure (driver search, offers,
assignments, `DeliveryFeeService`) already existed from Phase 8/13; this
phase extends it rather than replacing it.

### 19.1 `OFFER_SENT` — a genuinely new intermediate status

`DeliveryRequestStatus` gains `OFFER_SENT` between `SEARCHING` and
`ASSIGNED`: the request is waiting on a driver response, distinct from
"still searching, no offers out yet." `RejectionReason` gains
`WRONG_VEHICLE` (previously only `OTHER` covered it). Both are additive,
not renames — `REQUESTED`/`SEARCHING_DRIVER`/`DRIVER_ASSIGNED`/
`DRIVER_ARRIVING` from the spec's literal naming were deliberately *not*
added, since they're either exact synonyms of an existing value or have
no producing code path (see `enums.py`'s docstring for the full
per-name reasoning).

Introducing OFFER_SENT required auditing every existing
`status == SEARCHING` read-guard across the codebase (a full
`grep -rn "DeliveryRequestStatus.SEARCHING"` sweep) and widening the
ones that also needed to recognize OFFER_SENT — most critically
`DriverOfferService.accept()`'s race-condition guard, which would
otherwise have rejected every single accept once `find_and_offer()`
started setting OFFER_SENT the moment offers go out. Guards that must
stay SEARCHING-only (the realtime dashboard's "still searching" stat,
`list_stale_searching()`, the post-FAILED retry reset) were left
untouched.

### 19.2 Dynamic pricing — `pricing_rules` + `surge_rules`

`PricingRule` (name, optional vehicle_type/min_weight/max_weight,
base_price/per_km_price/weight_fee/time_multiplier, optional
active_from/active_to, enabled) is an optional, more-specific override
on top of the existing Phase 7/8 linear formula
(`delivery_base_price`/`delivery_price_per_km`/etc.) — when no rule
matches (both tables ship empty; admin populates them via
`/admin/pricing`), the legacy coefficients are still the fallback, so
"no configuration" is honest, exercised MVP behavior rather than an
invented example rule pretending to be real business data.
`PricingRuleRepository.find_match()` picks the most-specific enabled,
currently-active rule (vehicle-specific beats vehicle-agnostic; among
ties, narrowest weight span wins).

`SurgeRule` (min/max demand-supply ratio, multiplier, enabled) feeds the
surge component: `_demand_supply_ratio()` computes a live, platform-wide
`(SEARCHING + OFFER_SENT) / AVAILABLE drivers` ratio (no date-windowed
BI query needed — reuses existing `count_by_status()` repository
methods), `SurgeRuleRepository.find_match()` picks the highest
qualifying bucket, and the resulting multiplier is capped at
`max_surge_multiplier` before being applied.

`DeliveryFeeService` (not a new, parallel pricing service — see this
project's Phase 15 "N independent GMV formulas is an anti-pattern"
precedent) gained an optional `db: Session | None` constructor param,
gated by the `DYNAMIC_PRICING` feature flag: `db=None` or flag-off
preserves the exact legacy linear formula (verified byte-for-byte in
`tests/test_phase16_pure.py`); `db` present and the flag on adds
rule-matched base/distance/weight (or the legacy formula's own
components as fallback), an unconditional peak/night time surcharge,
and the gated surge component — clamped to
`[min_delivery_price, max_delivery_price]`.

`delivery_requests` gained four columns to store the full breakdown:
`time_fee`, `demand_fee`, `discount` (all nullable `Numeric(12,2)`,
`discount` always 0 for now — no discount-rule mechanism exists yet,
the column is a forward-compatible hook) and `pricing_version`
(`Integer`, default 1, non-null) — bumped every time
`recalculate_for_request()`/`apply_no_driver_bump()` writes a new
breakdown, so a client can detect "the price changed since I last saw
it" without diffing every field.

### 19.3 Price freeze — "ever assigned," not "actively assigned"

`DriverAssignmentRepository.has_ever_been_assigned()` checks for *any*
assignment row ever created for a delivery request, not just the
currently-active one — `DeliveryFeeService.assert_not_frozen()` keys off
this, so the price stays locked even across a later
cancellation/reassignment (a re-offered driver after a cancellation
still sees the exact price the first driver committed to). Recalculation
before that point (the no-driver price-bump escalation, §19.5) is
allowed freely; after it, `PriceFrozenError` (409) blocks any further
change.

### 19.4 Vehicle-type-required — a genuine pre-existing gap closed

`checkout_service.py` never set `DeliveryRequest.vehicle_type_required`
before this phase (always NULL) and never passed a vehicle type into fee
calculation, so `vehicle_fee` was 0 for every order in the platform's
history. `determine_required_vehicle_type()` (pure, config-driven via
`vehicle_weight_tier_thresholds`/`_types`, `weight_kg <= threshold`
picks the lightest fitting tier) is now called at checkout and wired
into both the fee calculation and the stored column — most deliveries
now carry a real vehicle surcharge for the first time, and dispatch's
existing `vehicle_type_required` filter (Phase 13) finally has real data
to filter on for orders placed through checkout.

### 19.5 `dispatch_logs` — per-round audit trail

Free-string `action` column (`"OFFER_SENT"`, `"OFFER_ACCEPTED"`,
`"OFFER_REJECTED"`, `"NO_CANDIDATE_FOUND"`, `"PRICE_RECALCULATED"`,
`"SMART_DISPATCH_DISABLED"`, `"DISPATCH_RETRY_FORCED"`,
`"DISPATCH_CANCELLED"`, ...) — same open-taxonomy convention as
`OutboxEvent.event_type`, not an enum, since this log is meant to grow
without a migration every time. Distinct from Phase 15's
`AnalyticsRepository.dispatch_stats()` (a date-range aggregate only):
this is the "why was this driver chosen, and what happened to this
delivery's dispatch" record, one row per decision, queryable per
delivery via `/admin/dispatch/{id}/logs`.

The no-driver price-bump escalation (spec §34, §114) lives in
`DriverMatchingService.find_and_offer()`'s `not candidates` branch: after
every search radius comes up empty, `search_attempts >= 2` (one clean
attempt at the original price first) and `DYNAMIC_PRICING` enabled
together trigger `DeliveryFeeService.apply_no_driver_bump()`, which adds
`no_driver_price_bump_percent` onto `demand_fee`/`total_price` (compounds
across repeated escalations, capped at `max_delivery_price`) and logs a
`PRICE_RECALCULATED` dispatch-log row.

### 19.6 `gps_anomalies` — basic heuristics, no ML ("AI shart emas")

`GpsAnomalyDetector` (`app/services/gps_anomaly_service.py`), called from
`LocationService.record()` against the driver's previous breadcrumb
(`DriverLocationRepository.get_latest_for_driver()`, added this phase),
runs three cheap checks and writes a `GpsAnomaly` row without ever
blocking the location update itself (admin-visibility signal only):

- `IMPOSSIBLE_SPEED` — implied speed between fixes exceeds
  `gps_max_plausible_speed_kmh`, when the interval is long enough for a
  reliable figure (`gps_min_interval_seconds_for_speed_check`).
- `LOCATION_JUMP` — a large distance jump inside too short an interval
  to trust a speed calculation at all.
- `FAKE_STATIONARY` — the device reports a real driving speed
  (`LocationUpdate.speed`, treated as m/s) while consecutive fixes sit
  within ~20m of each other; checked *before* the small-distance jitter
  guard that the other two checks use, since a tiny distance is the
  whole signal here, not noise to filter out.

### 19.7 Driver payout's surge share, driver quality score, cancellation penalty

`commission_service.py` gained `driver_payout_split_detailed()`
alongside the existing flat `driver_payout_split()` (still used for the
pre-accept offer-card earnings estimate): the surge/demand slice of a
delivery fee splits at its own `driver_surge_share_percentage` (typically
higher, since surge exists to pull more drivers onto the road under
scarcity), the rest splits at the ordinary `driver_payout_percentage` —
used at delivery completion, where the full price breakdown is
available.

`DriverQualityService` (`app/services/driver_quality_service.py`) is a
read-time-computed, non-stored combined reputation score (rating 30% /
completion 25% / acceptance 15% / cancellation 15% / on-time 15%,
distinct from the dispatch-time ranking weights in §19 config) — "don't
store what's computable," same precedent as
`DriverAssignmentRepository.cancellation_stats()`. On-time is measured
against the ETA promised on the `DriverOffer` the driver accepted
(`estimated_arrival_minutes`) vs. actual `assigned_at → arrived_at`
elapsed time, within a configurable tolerance.

Post-accept cancellation had zero consequence before this phase (only
offer-*rejection* had a cooldown). `DeliveryService._maybe_penalize_
cancellation()` reuses the exact same `DriverCooldown` mechanism with
`reason="REPEATED_CANCELLATION"`, triggered once a driver's
cancellations in a trailing window (`driver_cancellation_penalty_
window_hours`) cross `driver_cancellation_penalty_threshold`.

### 19.8 Proof-of-delivery and what else was surveyed and left alone

`driver_assignments` gained `proof_photo_url`/`proof_signature_url`
(nullable `Text`) — optional evidence, uploaded through the same
magic-byte-checked image pipeline product images already use (the
validation logic was extracted to `app/services/image_validation.py` so
a future fix to the sniffing rules applies to both upload paths, not
just whichever one someone remembered to update).

Explicitly deferred, not silently skipped: **parallel-offer dispatch**
(the `PARALLEL_OFFERS` feature flag exists and defaults off — sequential
dispatch is still the only implementation; the flag is the seam a future
architecture change would flip); **buyer-cancellation-fee-if-driver-
already-en-route** (spec §78) — building this correctly touches refund/
payment logic with real financial-policy questions (who receives the
fee, how it interacts with an in-flight refund) that aren't this
phase's to decide unilaterally, so it was left as a documented non-goal
rather than guessed at; a **real routing provider** — `RoutingProvider`
is genuinely pluggable and `CachedRoutingProvider` (Redis-backed,
keyed on rounded coordinates) is built and tested, but
`SimpleRoutingProvider` (haversine) remains the only implementation,
same as Phase 8; and the **100-concurrent-driver-accept load test** and
literal-scale load testing (10k online drivers, 100k deliveries/day) —
no live infrastructure exists in this sandbox to generate that load
against, same honesty note as every prior phase's load-test section. The
sequential half of the race-safety invariant (second accept after the
first already committed sees `DeliveryAlreadyAssignedError`) is covered
in `tests/test_phase16_dispatch_db.py`.

## 20. Marketplace, Product Discovery & B2B Ordering Engine (Phase 17)

A survey-first phase (Explore agent, 28 numbered areas) found most of the
core marketplace — products, categories, search, multi-farmer cart,
farmer-split checkout, stock reservation, order-item price snapshot,
reviews, favorites, addresses, IDOR guards, checkout idempotency — already
fully built across Phase 6/7/12. Eight new tables and a handful of new
`products`/`product_images` columns close the genuine gaps: wholesale
pricing, quality/origin/expiry/SKU metadata, an audit trail for price and
stock changes, B2B negotiation (RFQ/Quote), recurring-order architecture,
invoices, and farmer bulk import.

### 20.1 Product model extensions

`quality_grade` (enum: PREMIUM/A/B/STANDARD), `origin_region` (free text,
defaulted from the farm's own address city at creation, editable after),
`expiry_date`, and `sku` (unique, backend-generated —
`app/services/sku_service.py`, format `AGR-{region}-{product}-{seq}`,
e.g. `AGR-SAM-TOM-0001`) are additive columns on `products`.
`product_images` gained `is_primary` (exactly one per product, enforced
app-side by the one write path that sets it —
`ProductImageService.upload`/`set_primary`/`delete`). `product_unit`
widened with `BAG`/`CRATE` (spec §6) — additive, no existing row's unit
changes.

SKU generation transliterates Cyrillic product names to Latin first
(`app/utils/uzbek_transliteration.py`, shared with search normalization
below) before ASCII-folding — plain `unicodedata` NFKD folding alone
drops Cyrillic entirely (no ASCII-approximating decomposition the way
accented Latin has), which would have silently produced `XXX` codes for
every Cyrillic-named product. Caught by `tests/test_phase17_pure.py`
before it shipped.

### 20.2 Wholesale quantity-based pricing — `product_price_tiers`

An optional, more-specific override on top of `Product.price` (spec
§8-10), same "optional override on a flat fallback" shape as Phase 16's
`PricingRule`. `app/services/price_tier_service.py::calculate_unit_price()`
is the single source of truth: `CartService` calls it on every quantity
change (so `price_snapshot` always reflects the tier for the *current*
quantity, not just the price at add-time — the existing "price changed"
detection now also catches a quantity crossing into a different
bracket), and `CheckoutService`/`RfqService.accept_quote()` call it again
at order-creation time instead of reading `Product.price` directly. Every
downstream money field (`OrderItem.unit_price`/`total_price`, `Order.
subtotal`, the invoice) is tier-aware without a second formula existing
anywhere.

### 20.3 Stock display, freshness/quality filters, search normalization

`stock_display_for()` (`app/schemas/product.py`) computes IN_STOCK/
LOW_STOCK/OUT_OF_STOCK from `available_quantity` vs the configurable
`low_stock_threshold` — never the exact number unless the caller is the
owning farmer/admin (spec §58-59). `harvest_within_days` and
`quality_grade` are now real `ProductSearchFilters` fields, wired into
`ProductRepository.search()`.

Search normalization (spec §21 — "Tomato/tomato/Pomidor/помидор"):
`app/utils/uzbek_transliteration.py` implements the official Uzbek
Cyrillic↔Latin correspondence table — Cyrillic→Latin is a direct
character map, Latin→Cyrillic is a greedy longest-match tokenizer
(digraphs like `sh`/`ch`/`yo`/`oʻ`/`gʻ` must be checked before their
single-letter prefixes). `ProductRepository.search()`/`suggest()` try
the query as typed *and* its cross-script transliteration, OR'd
together — a `tsvector('simple', ...)` match on a Cyrillic-stored name
can never match a Latin-typed query on its own, since `'simple'` does no
stemming or script normalization. `ProductSort.BEST_MATCH` is now an
explicit alias for the relevance-tier ranking the search already applies
by default when a query is present.

### 20.4 Product report, price history, inventory ledger

`ProductReport` (spec §32) — buyer-initiated, `product_id`-scoped (not
`order_id`-scoped like the existing `Complaint`, since a product can be
reported before any order against it exists), same minimal
admin-reviewed-log shape as `MessageReport`.

`ProductPriceHistory` (spec §108) and `InventoryTransaction` (spec
§109-110) are both append-only audit trails alongside their existing
live mutable columns (`Product.price`/`available_quantity` stay
authoritative) — never a second source of truth, just "why did this
change." `InventoryTransactionType` (SALE/RESERVATION/RELEASE/ADJUSTMENT/
RESTOCK) is written at every real quantity-changing call site: SALE at
checkout's stock decrement, RELEASE in the stale-reservation worker,
RESTOCK/ADJUSTMENT (by sign of the delta) in `ProductService.
_apply_quantity_change`, RESTOCK on initial product creation.

### 20.5 B2B negotiation — `rfqs` / `quotes`

Buyer → RFQ → Farmer → Quote → Buyer Accept → Order (spec §83-88).
Scoped by `product_id` (matching the spec's literal table shape) rather
than a farmer/category field — a `Product` always belongs to exactly one
farmer, so an RFQ against a product is implicitly a request to that one
farmer; `quotes` stays its own table so a future "open to any farmer"
mode could add rows without a schema change. `RfqService.accept_quote()`
reuses `CheckoutService`'s private pickup-address-resolution and
group-numbering helpers (composition, not duplication) rather than
re-deriving that logic — an RFQ-derived order is always single-farmer/
single-item, so it skips the cart-splitting machinery entirely but
creates the exact same `OrderGroup`+`Order`+`OrderItem`+`StockReservation`
+`Invoice` shape a normal checkout would, at the quote's frozen price.

### 20.6 Recurring orders — architecture only

`RecurringOrder` (spec §89-91) ships as full CRUD (create/list/get/
pause/resume/cancel) with no scheduler reading `next_run_at` to actually
place an order yet — explicitly "MVP: architecture tayyor," matching the
spec's own scoping, not a claimed working auto-order feature.

### 20.7 Invoice — one per `Order`, auto-created at checkout

`Invoice` (spec §100-103) is 1:1 with `Order` (the per-farmer sub-order,
already the real seller/buyer/line-item unit after checkout's farmer
split) — not `OrderGroup`. Auto-created inside both `CheckoutService.
checkout()` and `RfqService.accept_quote()` at the moment each `Order`
is created, so "every order has an invoice" needs no follow-up job or
separate trigger. Line items are read from `order.items` at PDF-render
time (already an immutable price snapshot) rather than duplicated onto
the invoice row — only the invoice-specific fields (`invoice_number`,
tax/total at issue time) are stored. `invoice_number` sequencing
(`AGR-2026-000001`) is count-based, not a true DB sequence — a
defensible MVP simplification given order creation is already the
serialization point in this codebase's checkout flow.

### 20.8 Farmer CSV bulk import

`ProductBulkImportJob` (spec §62-64) — a dedicated, farmer-facing job
record (`BulkImportStatus`: QUEUED/PROCESSING/COMPLETED/FAILED) distinct
from Phase 11's generic `BackgroundJob` run-log, since this one carries
a structured per-row error report (`errors: JSONB`) a farmer can act on.
Each valid row is created through the exact same `ProductService.
create()` path a single manual create would use, so SKU generation,
origin-region defaulting, and farmer-approval-gated status resolution
never diverge between bulk and single-product entry. A bad row never
blocks the rest of the file. Duplicate detection (spec §65) is soft — an
exact, case-insensitive name match against the farmer's own catalog is
flagged as a row error, not silently created twice.

### 20.9 Redis caching

Categories (flat list), product detail, search suggestions, and
"popular products" (spec §138-139) — the four read-heavy, change-slowly
public GETs. `search()` itself is deliberately **not** cached — the
filter/sort/page combination space is too high-cardinality for a useful
cache key. Invalidated on price/stock/status/moderation change
(`invalidate_product_cache()`, called from `ProductService.update`/
`set_status`/`admin_moderate`) and on any category create/update/delete
— never just left to expire stale.

### 20.10 What was surveyed and left alone, or explicitly deferred

Buyer-facing pre-checkout price calculator (a standalone "quote this
distance+weight" tool) was not built — the admin `/admin/pricing/
simulate` endpoint (Phase 16) and the now-tier-aware cart already cover
the equivalent capability for staff/testing and for buyers respectively.
Cursor pagination (spec §113) was not adopted — every existing
marketplace list endpoint already uses offset pagination
(`Page[T]`/`page`+`page_size`), and switching only the new endpoints
would fragment the pagination contract across the API for no functional
gain at this data scale; documented as a deliberate consistency choice,
not an oversight. A real recurring-order scheduler, RFQ/Quote
expiration sweeps, and literal-scale concurrency/performance testing
(target: search <300ms, checkout calc <500ms, 100 simultaneous
checkouts on one product) were not executed — no live Postgres/Redis
instance exists in this sandbox to benchmark against, same honesty note
as every prior phase's performance section. `tests/test_phase17_
marketplace_db.py` covers the sequential half of the critical stock/
price/IDOR scenarios (spec §143-149); true concurrent-thread overselling
protection relies on `ProductRepository.lock_for_checkout()`'s existing
`SELECT ... FOR UPDATE` in sorted-id order, unchanged from Phase 7/12.

## 21. Payment, Wallet, Escrow & Financial System (Phase 18)

A survey-first phase (Explore agent) found the money-moving core —
`Payment`/`PaymentAttempt`/`PaymentWebhook`, `Wallet` (available/pending),
`FinancialTransaction` (single-row double-entry ledger), `Payout`,
`Refund`, `FinancialAuditLog`, `ReconciliationService`, the admin finance
dashboard — already fully built across Phase 7/10. Three new tables
(`escrows`, `disputes`, `commission_rules`) and a small set of additive
columns close the genuine gaps: a real hold-then-release gate on the
farmer's earning, buyer-initiated disputes that can freeze that gate, and
an optional per-seller-type commission override.

### 21.1 Money representation — kept `Decimal`/`Numeric(12,2)`, not integer minor units

The spec literally asked for integer minor units. Not done: every existing
money column across Phase 7/10/16/17 is `Numeric(12,2)` backed by
`Decimal`, with one shared `ROUND_HALF_UP` convention
(`commission_service.py::round_money`). Migrating dozens of already-shipped
tables to integer minor units is a high-risk schema-wide change wildly out
of proportion to what this phase needs; rejected and documented here
rather than silently ignored.

### 21.2 Escrow — `escrows`

One row per `Payment` (`Escrow.payment_id`, unique `order_id`).
`EscrowStatus`: HELD → RELEASE_PENDING → RELEASED, or → DISPUTED at any
point before RELEASED, or → REFUNDED/PARTIALLY_REFUNDED. Created the
instant a payment succeeds (`PaymentService._mark_paid_side_effects` →
`EscrowService.create_for_payment`); gates the *farmer's* leg only — the
same "optional override on a flat default" shape used everywhere else in
this codebase: `escrow_release_delay_hours` defaults to **0**, which
preserves the exact pre-Phase-18 instant-release-on-completion behavior
(`OrderStatusService._release_farmer_earning` now delegates to
`EscrowService.start_release`, but at delay=0 it still releases
synchronously in the same call). Only a deployment that sets a positive
delay gets real hold-then-release behavior, swept by the new
`jobs.escrow_release` beat task (`EscrowRepository.list_due_for_release`).

Driver delivery-fee earnings are **not** escrowed — `delivery_service.py`'s
existing release-on-delivery-completion path is untouched. Documented,
deliberate scope cut (see the model's own docstring): holding two
independent, already-correct release paths in one phase is disproportionate
risk versus building escrow for the leg the spec's dispute flow actually
needs (a buyer dispute is about the farmer's product, not the driver's
delivery fee).

### 21.3 Disputes — `disputes`

`Dispute` (spec §57-61) is distinct from the existing `Complaint` (Phase
13, delivery-quality) and `Refund` (Phase 10, buyer-initiated, doesn't gate
escrow). `DisputeService.open()` calls `EscrowService.open_dispute_hold()`,
moving the order's escrow to DISPUTED and freezing the ordinary
completion-triggered release path. `DisputeService.admin_resolve()` maps
`DisputeResolutionAction` to concrete effects:

- `REJECT` → `EscrowService.lift_dispute_hold()` (escrow becomes releasable
  again, exactly as if no dispute had opened).
- `RELEASE_FUNDS` → `EscrowService.release_now()` (release_now explicitly
  accepts DISPUTED, since resolving a dispute in the farmer's favor *is*
  the admin action meant to move it forward — no other status besides the
  three "already resolved" ones is rejected).
- `FULL_REFUND`/`PARTIAL_REFUND` → drives the existing `RefundService`
  (`request_refund` + `admin_approve`, reusing its provider-refund and
  wallet-clawback logic rather than reimplementing money movement) — its
  `_process()` now also calls `EscrowService.mark_refunded()` as a side
  effect, so *any* refund against an escrowed order (dispute-triggered or
  not) marks the escrow REFUNDED/PARTIALLY_REFUNDED. A refund that fails
  at the provider leaves the dispute OPEN (`DisputeRefundFailedError`)
  rather than falsely marking it resolved.

### 21.4 Commission rule override — `commission_rules`

`CommissionRule` (spec §38) — same "optional override on a flat fallback"
shape as Phase 16's `PricingRule`/Phase 17's `ProductPriceTier`: ships with
an empty seed table, `CommissionRuleRepository.find_match()` (most-specific
non-NULL-category rule wins) falls back to the flat
`platform_commission_rate` setting when nothing matches.
`PaymentService._post_to_ledger` looks up a rule scoped to
`RecipientType.FARMER` with `category_id=None` — an order's items can span
categories, so only category-agnostic rules are matched from checkout;
`rule.fixed_amount`/`min_amount`/`max_amount` exist on the model but are
**not applied yet** (only `percentage`), a deliberate MVP scope cut
documented inline rather than risking rounding/clamping interactions with
the two-leg commission split the ledger already does.

### 21.5 Commission-rate snapshot — read side, not just write side

`Payment.commission_rate_snapshot` (spec §42) freezes the rate actually
applied at payment time. Writing it alone would have been a half-fix: every
later farmer-payout calculation for the same order — completion
(`OrderStatusService._farmer_payout_amount`), cancellation reversal
(same method), escrow release (`EscrowService._farmer_earning_amount`), and
refund clawback proportion (`RefundService._process`) — now reads the
snapshot back via `CommissionService.snapshot_or_default(rate)` instead of
constructing a fresh flat-rate `CommissionService()`. Without this, a flat
rate or `CommissionRule` change between payment and completion/refund time
would make the buyer-side ledger commission entry and the farmer-side
payout amount silently disagree for the same order.

### 21.6 Payout extensions, not a renamed "Withdrawal" table

The spec's "Withdrawal" concept is the existing Phase 10 `Payout` model —
**not renamed** (the blast radius across model/service/API/frontend/tests
would be large for a pure rename); additive columns instead: `method`
(`PayoutMethod`) and `retry_count`. `PayoutService.admin_retry()` re-debits
the wallet and re-posts a FAILED payout to PENDING in place, capped at
`payout_max_retries`. `max_payout_amount` (0 = unlimited) is enforced
alongside the existing `min_payout_amount` check. `/api/v1/withdrawals`
(spec's literal path naming) is a thin role-agnostic wrapper over the same
`PayoutService`/`Payout` row — not a second table — resolving the caller's
owner_type/owner_id from whichever of `farmer_profile`/`driver_profile`
the authenticated user has.

### 21.7 Wallets widened to buyers

`WalletOwnerType.BUYER` — `GET /buyer/wallet` returns a real,
freshly-created zero-balance wallet today (nothing in this codebase credits
a buyer wallet yet; refunds go back to the original payment method, not
store credit). Real, queryable infrastructure a future store-credit feature
can land in without a schema change, not a decorative field.

### 21.8 Scheduled jobs

`jobs.escrow_release` (every 300s — sweeps `RELEASE_PENDING` escrows past
their hold window; a no-op under the default delay=0) and
`jobs.payment_timeout_check` (every 60s — fails any `Payment` stuck
PROCESSING past `payment_verify_after_seconds` with no confirming
webhook, since `MockPaymentProvider` has no async status to re-poll). The
existing daily `jobs.financial_reconciliation` (Phase 15) already covers
the "batch provider-vs-ledger reconciliation" need; not duplicated.

### 21.9 Admin finance dashboard extension

`AdminFinanceDashboardRead` gained `pending_escrow`
(`EscrowRepository.sum_held_and_pending()` — HELD+RELEASE_PENDING+DISPUTED,
a liability figure with no date-range scope, unlike the rest of the
dashboard), `commission_total` (gross, pre-refund), and `net_revenue`
(currently identical to the existing `platform_revenue` field — kept for
backward compatibility — since no other platform-side deduction, e.g.
payment-processing fees, is modeled in this MVP; the two would diverge the
day one is added).

### 21.10 What was surveyed and left alone, or explicitly deferred

Admin payment-method enable/disable (spec §19) was **not** built — checked
first and confirmed genuinely decorative: `PaymentService.pay()` hardcodes
`PaymentMethod.MOCK` unconditionally, there is no buyer-facing
payment-method selection anywhere to gate, and `PaymentRead.payment_method`
is a pure read reflection of whatever the row already stored. Building an
admin toggle nobody's checkout path reads would be dead configuration —
against this project's own no-speculative-config convention — so it's
deferred until a real method-selection flow exists to gate. A `Money`
value-type dataclass (spec §5, for new code only, not a migration) was not
built — the existing `Decimal`+`round_money()` convention already gives
every Phase 18 addition the same safety without a new abstraction layer.
Admin/farmer/buyer finance frontend (dispute review UI, commission-rule
CRUD, escrow visibility) was not built — no admin frontend exists yet even
for the Phase 10 finance features this phase extends, matching every prior
phase's deferral of frontend work. Literal-scale concurrency/security test
scenarios (spec §117-126: double-payment/refund/payout race conditions,
idempotency-key replay under load) were written as intent in
`tests/test_phase18_financial_db.py` where the underlying mechanism
(`SELECT ... FOR UPDATE` row locks in `WalletService`, already exercised by
Phase 10) makes them structurally safe, but not executed under real
concurrent load — no live Postgres instance in this sandbox, same honesty
note as every prior phase.

## 22. Admin Panel, Analytics, AI & Platform Intelligence (Phase 19)

A survey-first phase (Explore agent, ~40 numbered areas) found the admin
core — RBAC, audit log, platform settings, feature flags, farmer/driver
verification, product/category moderation, order/delivery admin views,
driver reassignment — and most of Phase 15's analytics surface (KPIs,
funnel, D1/D7/D30 retention, monthly cohort, region/demand-supply/heatmap,
leaderboards, revenue breakdown, report scheduler/export) already fully
built. This phase reconciles a handful of naming gaps, closes real
visibility/enforcement gaps (escrow admin API, commission-rule admin API,
required-rejection-reason, required-reassign-reason, document-level
review), and builds the genuinely new territory: fraud/risk scoring, an
AI layer built entirely on rule-based fallback logic (spec's own explicit
allowance — "AI unavailable -> simple moving average"), admin MFA, GDPR
data requests, and A/B testing architecture.

### 22.1 RBAC/permission naming — not renamed, extended

Spec §33-35 names roles (FINANCE_ADMIN/SUPPORT_ADMIN/LOGISTICS_ADMIN/
MODERATION_ADMIN/ANALYTICS_ADMIN) and permission codes (`users.write`,
`orders.manage`, `finance.read`, `refund.manage`, `payout.manage`,
`dispute.manage`) that don't literally match this codebase's existing
Phase 11 RBAC (`ADMIN`/`MODERATOR`/`FINANCE_MANAGER`/`LOGISTICS_MANAGER`/
`SUPPORT_MANAGER`; `users.update`, `orders.update`+`orders.cancel`,
`payments.read`+`wallets.read`+`reports.read`, `refunds.manage`,
`payouts.manage`, `disputes.manage`). Not renamed — the capabilities the
spec's names describe already exist under different, equally-valid
strings, and renaming a permission code shipped since Phase 11 (any stale
`role_permissions` row referencing the old code would silently lose
meaning — `Permission.code`'s own docstring already forbids this) is a
large-blast-radius, zero-functional-gain change. New Phase 19 permission
codes (`escrows.read`, `risk.read`, `risk.manage`, `ai.read`,
`buyers.verify`, `experiments.manage`, `data_requests.manage`) follow the
existing `resource.action` convention instead of the spec's literal
strings, for the same consistency reason.

### 22.2 Fraud/risk scoring — `risk_scores`

`RiskScore` (spec §67-77) — one row per `(entity_type, entity_id)`,
recomputed in place by `RiskScoringService.score_user`/`score_order` on
demand (spec §72: "MVP: rule-based," not a continuously-running
classifier — there's no labeled training data to run one against).
`signals` (JSONB) records `{rule_name: points}` for every rule that fired,
so an admin reviewing `/admin/risk/users` sees *why* a score is what it
is. Rules implemented: a burst of failed payments in a 10-minute window
(+30, spec §73's own example), N+ accounts sharing a push-notification
device token (+40, spec §73's example — "device fingerprint" reuses the
existing `UserDevice.device_token` registry from Phase 9 rather than
adding new client-side fingerprinting collection, a privacy-safe but
coarser signal), unusual refund volume in 30 days (+25, spec §73's
example), and two extensions matching the spec §68 signal list: rapid
cancellations and (order-scoped) a high-value order from a brand-new
account or a refund requested minutes after payment. `RiskLevel`
(LOW/MEDIUM/HIGH/CRITICAL) bands the 0-100 score at 25/50/75.

### 22.3 AI layer — rule-based fallback is the actual deliverable, not a stub

`app/services/ai_provider.py`'s `AIProvider` interface has exactly one
implementation, `RuleBasedFallbackProvider` — there is no real LLM
integration anywhere in this project (confirmed absent: no API key
config, no AI client dependency). This isn't a corner cut for time; spec
§59/§135 explicitly require "AI unavailable -> simple moving average" /
"AI failure -> rule-based system... never crash," and every AI-adjacent
feature here *is* that fallback, not a stand-in waiting to be replaced:

- **Forecasting** (spec §56-59): `ForecastService` — a trailing-14-day
  moving average extended flat across the horizon, with a simple
  confidence penalty (narrower for a longer horizon or a thinner sample,
  spec §132's "show *some* uncertainty," not a fitted interval).
- **Price recommendation** (spec §60-61): `PriceIntelligenceService` —
  blends the product's own price with its category's recent average
  selling price, adjusted by a stock-days-remaining-vs-recent-demand
  ratio. Explicitly advisory (spec §61: "majburiy emas") — nothing
  applies it automatically. Season is **not** modeled (would need
  multiple years of history this MVP dataset doesn't have).
- **Recommendations** (spec §62-65): `RecommendationService` — products
  ranked by the buyer's own purchase-category history (falling back to
  the existing Phase 17 popular-products list for a buyer with no
  history yet), farmers ranked by rating + completed-order volume
  (price-competitiveness and buyer-distance ranking are **not**
  implemented — both need real features, normalized cross-catalog price
  comparison and a buyer-address-to-farm geodistance query, disproportionate to this phase's remaining scope).
  Driver ranking for dispatch already existed (Phase 8/16
  `DriverMatchingService`) and wasn't rebuilt.
- **Admin assistant** (spec §94-99): `AIAssistantService` — pattern-
  matches a small set of known question shapes (GMV today, top product,
  region with declining orders) to existing analytics queries; anything
  unmatched gets an honest "I don't understand yet" rather than an
  invented answer. Read-only by construction (spec §95) — every matched
  path is a lookup, never a mutation, so there's no confirmation step to
  build. This *is* spec §131's hallucination protection in concrete
  form: there's no generative step that could invent a statistic,
  because there's no generation at all. Every call is logged
  (`AIQueryLog` — category/query/response/latency/model/cost, phone/email
  patterns masked before storage) and rate-limited (spec §98).

### 22.4 Admin MFA — TOTP, hand-rolled, no new dependency

`AdminUser.two_factor_enabled` existed as a schema stub since Phase 11
with nothing behind it (confirmed by the survey). `app/core/totp.py`
implements RFC 6238 with stdlib `hmac`/`hashlib`/`base64` — verified
against the RFC's own Appendix B test vector — rather than adding
`pyotp`. The secret is Fernet-encrypted at rest (`app/core/crypto.py`,
keyed off the existing `jwt_secret_key`; `cryptography` is already an
installed transitive dependency of `python-jose[cryptography]`, so this
adds no new package either). `AdminAuthService.login()` gained an
optional `mfa_code` parameter: omitted on the first attempt, the account
having `two_factor_enabled` raises `MFA_CODE_REQUIRED` and the client
re-submits the same login request with the code filled in. A login from
an IP that doesn't match the account's last known one is logged to the
audit trail (spec §110) — flagged for review, not blocked, since IP
alone would false-positive on a traveling admin. Reauthentication-for-
sensitive-actions (spec §109) was **not** built — a step-up auth
middleware is a larger architectural change than this phase's remaining
budget allows; documented as a deferred gap.

### 22.5 GDPR-style data requests — `data_requests`

`DataRequest` (spec §106-107) — export is processed synchronously (a
single user's own data is small) and covers the core profile plus role-
specific fields and an activity summary, **not** a byte-for-byte dump of
every table the account touches (order line items, chat messages, etc.);
documented as a real but partial implementation. Deletion always stays a
request an admin reviews — approving one deactivates the account
(`UserAccountStatus.DEACTIVATED`, reversible) but does **not** hard-
delete or scrub rows, since payment/ledger/tax-relevant history may need
to survive under retention rules the requester can't waive themselves
(spec §107's own caveat) — a full "erase everything except what
compliance requires" pipeline is a separate, larger feature.

### 22.6 A/B testing — architecture only

`Experiment`/`ExperimentVariant`/`ExperimentAssignment` (spec §102-103) —
same "ships as real CRUD + working assignment logic, no engine wired to
real traffic" scoping as Phase 17's `RecurringOrder`. `ExperimentService.
variant_for()` is genuinely deterministic (SHA-256 hash-bucketed per
user, stable across calls, persisted on first assignment) — but nothing
in this codebase currently has two UI variants to diverge into, so no
endpoint calls it yet. Building that without a second real UI path to
control would be dead code with nothing to gate.

### 22.7 Closed visibility/enforcement gaps

- **Admin escrow API** (`/admin/escrows`) and **admin commission-rule
  CRUD** (`/admin/commission-rules`) — both flagged by the Phase 18
  survey as model/service/permission-complete but endpoint-less; closed
  here as thin routers over the existing repositories/services.
- **Product moderation required-rejection-reason** (spec §18) — accepted
  but never enforced before this phase; `ProductService.admin_moderate`
  now raises `REJECTION_REASON_REQUIRED` for REJECTED/SUSPENDED/the new
  ARCHIVED status without one.
- **Driver reassignment required-reason** (spec §26) — same fix,
  `DeliveryService.admin_reassign` now raises `REASSIGN_REASON_REQUIRED`.
- **Document-level approve/reject** (spec §15) — `FarmerDocument.status`
  had a column but no endpoint ever set it past PENDING; `FarmerDocumentService.admin_review()` closes this.
- **Buyer business verification** (spec §13-14) — `BuyerProfile` had no
  verification state machine at all; added `verification_status`
  (reusing the existing shared `VerificationStatus` enum, same as
  farmer/driver) — review-only, nothing currently gates checkout/RFQ on
  it (documented, not an oversight).

### 22.8 Analytics extensions

DAU/WAU/MAU (spec §42 — distinct `analytics_events` actors in the
trailing 1/7/30-day window, the broadest honest definition available
without a dedicated session/login log), a product-level VIEW -> CART ->
ORDER_CREATED(=checkout in this architecture) -> PAYMENT -> COMPLETED
funnel (spec §49 — distinct from the pre-existing Phase 15 *registration*
funnel; the new `CART_CREATED` analytics event fires once per distinct
product added to cart, not per quantity bump), abandoned-cart/abandoned-
checkout queries (spec §50-51, computed directly from `CartItem`/`Order`/
`Payment` rather than depending on event-log backfill), and zero-result
search tracking (spec §80-82 — `SearchHistory.result_count`, a new
nullable column; pre-Phase-19 rows have `NULL` and are excluded rather
than miscounted as zero-result). Three new alert-rule metrics
(`fraud_spike`, `ledger_mismatch` — reads the existing daily
reconciliation output, `queue_failure`) register in the same
`_METRICS` dict every other alert already uses; a fourth spec-named
metric, "delivery-failure-spike," was **not** added as a separate metric
— it would be mathematically identical to the pre-existing `no_driver_rate`
in this schema (both key off `DeliveryRequestStatus.FAILED`, the only
failure-terminal delivery state that exists), so adding it would be pure
duplication, not a new signal.

### 22.9 System health + admin dashboard caching

`SystemHealthRead` gained `queue_depth` (pending+running `BackgroundJob`
rows plus pending `OutboxEvent` rows — the closest available proxy to a
real broker queue-length metric). API latency, 5xx error rate, and
CPU/RAM/DB-connection-pool metrics (spec §88) are **not** included — they
need a real APM/metrics layer (Prometheus, a request-timing middleware
with a time-series store) this project doesn't have and can't
meaningfully simulate in a dev sandbox with no live traffic; documented
as a deferred gap rather than faked with placeholder numbers. The admin
dashboard overview (`GET /admin/dashboard`) gained a short (15s) Redis
TTL cache (spec §144) — short enough to stay within spec §3/§141's
"realtime, <1s" requirement while absorbing repeated polling.

### 22.10 What was surveyed and left alone, or explicitly deferred

Admin/farmer/buyer frontend for every new Phase 19 surface was **not**
built — no admin frontend exists yet even for Phase 16/17/18's backend-
complete features (dispatch/pricing, buyers, disputes), a three-phase-
consistent precedent this phase follows rather than breaks. Literal
CPU/RAM/API-latency system monitoring, literal-scale performance targets
(spec §141: dashboard <1s, analytics <2s, search <300ms, risk scoring
<500ms) and the full concurrency/security test matrix (spec §136-140)
were not benchmarked or executed under load — no live Postgres/Redis/
traffic exists in this sandbox, the same honesty note as every prior
phase; `tests/test_phase19_admin_db.py` covers the sequential-logic half
of the new critical scenarios (risk scoring, moderation-reason
enforcement, MFA round-trip, data requests, experiment assignment,
admin escrow/commission-rule CRUD) but was not run against a real
database. A literal database-level per-table row-count audit reconciling
spec §142's index list beyond the three genuinely-missing indexes found
(`orders.created_at`, `payments.status`, plus the new `risk_scores.score`)
was not performed — `analytics_events(event_name)`/`orders(status)`/
`users(role)` were already indexed pre-Phase-19, confirmed by reading
each model rather than assumed.

