# Agrosotib — API Architecture

## 1. Konventsiyalar

- Base path: `/api/v1/...` (versiyalash boshidanoq)
- Format: JSON, `Content-Type: application/json`
- Auth: `Authorization: Bearer <access_token>`
- Pagination: `?page=1&page_size=20` → response'da `{ items, total, page, page_size }`
- Xato formati (barcha endpointlarda bir xil — `app/main.py` exception handlerlari orqali):
  ```json
  { "success": false, "error": { "code": "INVALID_OTP", "message": "..." } }
  ```
  Barcha kod qiymatlari: `docs/business-logic.md` va `app/core/exceptions.py`.
- Swagger/OpenAPI: FastAPI avtomatik `/docs` va `/openapi.json` orqali generatsiya qiladi — qo'lda yozilmaydi

## 2. Auth ✅ (Phase 3)

Phone + OTP → JWT (access 15 daqiqa / refresh 30 kun, rotation bilan) → role selection → RBAC.
To'liq amalga oshirilgan (`backend/app/api/v1/auth.py`).

| Method | Endpoint | Auth | Tavsif |
|---|---|---|---|
| POST | `/auth/send-otp` | — | Telefon raqamga OTP yuborish (rate-limited: 3/daqiqa, 10/soat) |
| POST | `/auth/verify-otp` | — | OTP tasdiqlash → access/refresh token juftligi. Yangi user bo'lsa `role: null`, `is_new_user: true` |
| POST | `/auth/refresh` | — | Refresh token rotation — eski token revoke, yangi juftlik qaytariladi |
| POST | `/auth/logout` | — | Berilgan refresh tokenni revoke qilish |
| POST | `/auth/logout-all` | Bearer | Userning barcha refresh tokenlarini revoke qilish |
| GET | `/auth/me` | Bearer | Joriy user (`id, phone, full_name, role, is_verified, is_active, created_at`) |
| POST | `/auth/select-role` | Bearer | `role`ni birinchi marta tanlash (FARMER/BUYER/DRIVER) + mos profil yaratish. Bir marta ishlaydi, ADMIN tanlab bo'lmaydi |
| GET | `/auth/roles` | — | Tanlash mumkin bo'lgan rollar ro'yxati (ADMIN chiqarilgan) |

**Rol asosidagi himoya:** `require_role(*roles)` dependency — 401 (`UNAUTHORIZED`) autentifikatsiyalanmagan so'rovda, 403 (`FORBIDDEN`) noto'g'ri rolda, 403 (`ACCOUNT_DISABLED`) `is_active=false` userda. ADMIN role faqat seed/DB orqali beriladi — public registration yo'q (`docs/business-logic.md`).

## 3. Farmer ✅ (Phase 4)

To'liq amalga oshirilgan (`backend/app/api/v1/farmer.py`, `admin_farmers.py`). Buyer/Driver profil
endpointlari keyingi fazalarda (5, 8) qo'shiladi.

| Method | Endpoint | Auth | Tavsif |
|---|---|---|---|
| GET | `/farmer/profile` | FARMER | O'z profili (`business_name, description, phone, full_name, rating, total_sales, verification_status, status, ...`) |
| PUT | `/farmer/profile` | FARMER | `business_name`/`description`ni yangilash — `phone` bu orqali o'zgartirilmaydi |
| POST | `/farmer/farms` | FARMER | Xo'jalik qo'shish — `address_id` yoki inline `address` (yangi manzil yaratadi) |
| GET | `/farmer/farms` | FARMER | O'z xo'jaliklari ro'yxati |
| GET/PUT/DELETE | `/farmer/farms/{farm_id}` | FARMER | Egalik tekshiriladi (403 boshqa fermer xo'jaligiga). DELETE — mahsulotsiz bo'lsa hard delete, mahsulot bog'langan bo'lsa `is_active=false` (soft delete) |
| GET | `/farmer/dashboard` | FARMER | Statistikalar — barchasi `products`/`orders`/`transactions`dan real hisoblanadi |
| GET | `/farmers/{farmer_id}` | — | Public profil (buyer uchun) — `phone`, aniq koordinata, balans **hech qachon** chiqmaydi |
| GET | `/admin/farmers` | ADMIN | Filter/qidiruv/pagination (`Page[AdminFarmerRead]`) |
| GET | `/admin/farmers/{farmer_id}` | ADMIN | Farmer tafsilotlari + `farms_count` |
| PATCH | `/admin/farmers/{farmer_id}/verification` | ADMIN | `{"status": "APPROVED"\|"REJECTED", "note": "..."}` — `admin_actions`ga yoziladi |
| PATCH | `/admin/farmers/{farmer_id}/status` | ADMIN | `{"status": "ACTIVE"\|"SUSPENDED", "note": "..."}` — `admin_actions`ga yoziladi |

**`require_approved_farmer()` dependency** (`app/core/dependencies.py`) — Phase 5+ uchun tayyor: rol
FARMER emas bo'lsa 403 `FORBIDDEN`, `verification_status != APPROVED` bo'lsa 403
`FARMER_NOT_APPROVED`, `status == SUSPENDED` bo'lsa 403 `FARMER_SUSPENDED`. Hozircha Phase 4'ning
o'z endpointlari buni ishlatmaydi (profil/xo'jalik to'ldirish APPROVED bo'lishdan oldin ham kerak) —
faqat kelgusi mahsulot/buyurtma endpointlari uchun.

## 4. Buyer ✅ (Phase 5)

To'liq amalga oshirilgan (`backend/app/api/v1/buyer.py`, `favorites.py`, `admin_buyers.py`).

| Method | Endpoint | Auth | Tavsif |
|---|---|---|---|
| GET | `/buyer/profile` | BUYER | O'z profili (`company_name, business_type, tax_id, description, phone, full_name, rating, status, ...`) |
| PUT | `/buyer/profile` | BUYER | `company_name`/`business_type`/`tax_id`/`description`ni yangilash — `phone` o'zgartirilmaydi |
| GET | `/buyer/dashboard` | BUYER | Statistikalar — `orders`/`favorites`/`addresses`dan real hisoblanadi |
| POST | `/buyer/addresses` | BUYER | Manzil qo'shish. `is_default=true` bo'lsa eski default bitta tranzaksiyada bekor qilinadi |
| GET | `/buyer/addresses` | BUYER | O'z manzillari ro'yxati |
| GET/PUT/DELETE | `/buyer/addresses/{address_id}` | BUYER | Egalik tekshiriladi (403 boshqa buyer manziliga) |
| POST/DELETE | `/buyer/favorites/farmer/{farmer_id}` | BUYER (ACTIVE) | Fermerni sevimlilarga qo'shish (idempotent) / olib tashlash |
| POST/DELETE | `/buyer/favorites/product/{product_id}` | BUYER (ACTIVE) | Mahsulotni sevimlilarga qo'shish (idempotent, 404 agar mahsulot yo'q bo'lsa) / olib tashlash |
| GET | `/buyer/favorites/farmers` | BUYER | Sevimli fermerlar (pagination, fermer nomi/reytingi bilan) |
| GET | `/buyer/favorites/products` | BUYER | Sevimli mahsulotlar (pagination) |
| GET | `/admin/buyers` | ADMIN | Filter/qidiruv/pagination (`Page[AdminBuyerRead]`) |
| GET | `/admin/buyers/{buyer_id}` | ADMIN | Buyer tafsilotlari |
| PATCH | `/admin/buyers/{buyer_id}/status` | ADMIN | `{"status": "ACTIVE"\|"SUSPENDED", "note": "..."}` — `admin_actions`ga yoziladi |

**`require_buyer()` / `require_active_buyer()`** (`app/core/dependencies.py`) — `require_buyer` istalgan
BUYER uchun (profil/manzil boshqarish SUSPENDED holatda ham ishlaydi); `require_active_buyer` esa
xarid bilan bog'liq amallar (hozircha favorites, Phase 6-7'da cart/order) uchun — `status == SUSPENDED`
bo'lsa 403 `BUYER_SUSPENDED`.

**Favorite idempotentligi:** POST favorite endpointi allaqachon sevimli bo'lgan nishonga qayta
yuborilsa xato bermaydi — mavjud yozuvni qaytaradi (parallel so'rovlar `favorites` jadvalining partial
unique indexi orqali xavfsiz, race holatida `IntegrityError` ushlanib mavjud yozuv qaytariladi).

## 5. Products & Cart ✅ (Phase 6)

To'liq amalga oshirilgan (`backend/app/api/v1/products.py`, `farmer_products.py`,
`categories.py`, `cart.py`). Checkout/order — §6 (Phase 7) ga qarang.

**Public (auth talab qilinmaydi, faqat `ACTIVE` mahsulotlar ko'rinadi):**

| Method | Endpoint | Tavsif |
|---|---|---|
| GET | `/products` | Qidiruv/filter/sort/pagination — pastdagi query params |
| GET | `/products/search` | `GET /products`ning `q` majburiy bo'lgan aliasi |
| GET | `/products/{slug}` | Mahsulot detali — `view_count`ni oshiradi. Fermerning telefon/aniq koordinatasi hech qachon chiqmaydi |
| GET | `/products/{slug}/similar` | O'xshash mahsulotlar (bir xil kategoriya/fermer/narx ±20%/shahar — AI emas) |
| GET | `/categories` | Faol kategoriyalar ro'yxati |

**Query params (`GET /products`):** `q`, `category_id`, `min_price`, `max_price`,
`min_quantity`, `max_quantity`, `unit`, `city`, `district`, `delivery_available`,
`pickup_available`, `min_farmer_rating`, `lat`+`lng`(+`radius_km`), `sort`
(`newest`/`popular`/`price_asc`/`price_desc`/`distance`/`rating`)

**Farmer (`require FARMER`, egalik tekshiriladi — 403 boshqa fermer mahsulotiga):**

| Method | Endpoint | Tavsif |
|---|---|---|
| POST | `/farmer/products` | Yangi mahsulot. APPROVED+ACTIVE bo'lmagan fermer so'ragan `ACTIVE` status ham majburan `DRAFT`ga tushadi; SUSPENDED fermer umuman yarata olmaydi |
| GET | `/farmer/products` | O'z mahsulotlari (har qanday status, filter/sort/pagination) |
| GET/PUT | `/farmer/products/{id}` | Bittasini olish/yangilash |
| PATCH | `/farmer/products/{id}/status` | DRAFT/ACTIVE/INACTIVE — `OUT_OF_STOCK` to'g'ridan-to'g'ri o'rnatilmaydi (miqdordan avtomatik chiqadi) |
| DELETE | `/farmer/products/{id}` | Buyurtma tarixi bo'lmasa hard delete, bo'lsa `INACTIVE` (soft delete) |
| POST | `/farmer/products/{id}/images` | Rasm yuklash — JPG/PNG/WEBP, max 5MB, magic-byte tekshiruvi bilan |
| DELETE | `/farmer/products/{id}/images/{image_id}` | Rasmni o'chirish |

**Cart (`require BUYER`; mutatsiyalar `require_active_buyer` — SUSPENDED buyer faqat ko'ra oladi):**

| Method | Endpoint | Tavsif |
|---|---|---|
| GET | `/buyer/cart` | Joriy savat (`items_total`, `farmers_count` bilan) |
| POST | `/buyer/cart/items` | Savatga qo'shish — mahsulot allaqachon bor bo'lsa miqdor qo'shiladi (combine) |
| PUT | `/buyer/cart/items/{item_id}` | Miqdorni o'zgartirish |
| DELETE | `/buyer/cart/items/{item_id}` | Savatdan o'chirish |
| DELETE | `/buyer/cart` | Savatni butunlay tozalash |
| GET | `/buyer/cart/validate` | Checkout-oldi tekshiruv (mahsulot ACTIVE, fermer APPROVED+ACTIVE, miqdor va narx o'zgarmaganligi) — buyurtma yaratmaydi, Phase 7'ning checkout endpointi shuni chaqiradi |

## 6. Buyer Checkout, Orders & Payments ✅ (Phase 7)

To'liq amalga oshirilgan (`backend/app/api/v1/buyer_checkout.py`, `buyer_orders.py`). Real
Click/Payme integratsiyasi yo'q — `MockPaymentProvider` (spec §50). To'lovdan keyingi ledger/wallet/
refund/payout oqimi Phase 10 — §14ga qarang.

| Method | Endpoint | Auth | Tavsif |
|---|---|---|---|
| POST | `/buyer/checkout` | BUYER (ACTIVE) | Savatni tekshiradi, fermerlar bo'yicha guruhlab bitta `OrderGroup` + har fermer uchun alohida `Order` yaratadi, stockni kamaytiradi, savatni tozalaydi. `Idempotency-Key` header qo'llab-quvvatlanadi — bir xil key bilan qayta yuborilgan so'rov birinchi muvaffaqiyatli javobni qaytaradi |
| GET | `/buyer/orders` | BUYER | O'z buyurtmalari — filter: `status`, `date_from`, `date_to`, `farmer_id`; pagination |
| GET | `/buyer/orders/{order_id}` | BUYER | Buyurtma detali + status tarixi + manzillar. Fermerning telefon/aniq koordinatasi chiqmaydi |
| POST | `/buyer/orders/{order_id}/cancel` | BUYER (ACTIVE) | Faqat `PENDING`/`CONFIRMED`/`FARMER_ACCEPTED`dan ruxsat etiladi, aks holda `INVALID_CANCELLATION` |
| POST | `/buyer/orders/{order_id}/pay` | BUYER (ACTIVE) | Mock to'lov. Summani backend `order.total_amount`dan oladi — client hech qanday summa yubormaydi (spec §29). `Idempotency-Key` header (ixtiyoriy) + body'da `{"test_scenario": "TEST_SUCCESS"\|"TEST_FAILED"\|"TEST_PENDING"}` (ixtiyoriy, faqat test uchun) qo'llab-quvvatlanadi; rate-limited (`PAYMENT_RATE_LIMIT_PER_MINUTE`, §14) |
| GET | `/buyer/orders/{order_id}/payment` | BUYER | Joriy to'lov holati |
| POST | `/buyer/orders/{order_id}/payment/retry` | BUYER (ACTIVE) | Faqat `FAILED` to'lovni qayta urinish |
| GET | `/buyer/order-groups` | BUYER | O'z checkout guruhlari — filter: `status`, `date_from`, `date_to`; pagination |
| GET | `/buyer/order-groups/{group_id}` | BUYER | Guruh ichidagi barcha orderlar + umumiy summalar |

**Checkout validatsiyasi (POST /buyer/checkout, 13 ta tekshiruv, spec §5):** buyer ACTIVE, savat
bo'sh emas, mahsulot ACTIVE (OUT_OF_STOCK ham shu bilan qamrab olinadi), fermer APPROVED, fermer
ACTIVE, miqdor mavjud (`QUANTITY_TOO_HIGH`), minimal buyurtma bajarilgan
(`QUANTITY_TOO_LOW`), manzil buyerga tegishli (`ADDRESS_NOT_FOUND`), delivery method uchun manzil
kerakligi (`DELIVERY_ADDRESS_REQUIRED` — faqat PICKUP manzilsiz ishlaydi), mahsulotning
delivery/pickup imkoniyati mos kelishi (`DELIVERY_METHOD_NOT_SUPPORTED`), narx o'zgarmaganligi
(`PRICE_CHANGED`, 409), miqdor musbat (`INVALID_QUANTITY`). Xatolik bo'lsa **hech narsa
yaratilmaydi** — bitta uncommitted DB transaction, oxirida faqat bitta `commit()` (spec §12).

**Concurrency (spec §7):** checkout boshida barcha tegishli mahsulotlar ID bo'yicha saralangan
tartibda `SELECT ... FOR UPDATE` bilan qulflanadi (`ProductRepository.lock_for_checkout`) — ikkita
buyer bir xil mahsulotni bir vaqtda sotib olishga urinsa, faqat biri to'liq muvaffaqiyatli bo'ladi.

**Fermerlar bo'yicha bo'lish:** savatdagi mahsulotlar `farmer_id` bo'yicha guruhlanadi; har bir
guruh uchun alohida `Order` (`order_number = "{group_number}-A"`, `"-B"`, ...) yaratiladi, hammasi
bitta `OrderGroup`ga bog'langan (`docs/database.md` §1/§7).

## 7. Farmer Orders ✅ (Phase 7)

To'liq amalga oshirilgan (`backend/app/api/v1/farmer_orders.py`). Egalik har doim tekshiriladi —
boshqa fermer orderiga kirish 404 (mavjudligini ham bildirmaydi, IDOR yo'q).

| Method | Endpoint | Tavsif |
|---|---|---|
| GET | `/farmer/orders` | O'z buyurtmalari — filter: `status`, `date_from`, `date_to`; pagination |
| GET | `/farmer/orders/{order_id}` | Buyurtma detali. Buyer'ning faqat `company_name`i ko'rinadi (private ma'lumot chiqmaydi) |
| POST | `/farmer/orders/{order_id}/accept` | `CONFIRMED → FARMER_ACCEPTED` (buyer to'lovni allaqachon amalga oshirgan bo'lishi kerak) |
| POST | `/farmer/orders/{order_id}/reject` | `{"reason": "PRODUCT_UNAVAILABLE"\|"TOO_LARGE"\|"FARMER_BUSY"\|"PRICE_ERROR"\|"OTHER"}` — faqat `PENDING`dan, `CANCELLED`ga o'tadi, kamaytirilgan stock qaytariladi |
| POST | `/farmer/orders/{order_id}/preparing` | `FARMER_ACCEPTED → PREPARING` |
| POST | `/farmer/orders/{order_id}/ready` | `PREPARING → READY_FOR_PICKUP`. PICKUP bo'lsa buyerga bildirishnoma, AGROSOTIB_DRIVER bo'lsa `DRIVER_SEARCHING`ga o'tadi (haqiqiy matching — Phase 9) |

**Order state machine** (`OrderStatusService`, `docs/database.md` §7) — har bir status
o'zgarishi grafik orqali tekshiriladi, ruxsatsiz o'tish `400 INVALID_ORDER_TRANSITION`. Hech qaysi
route/service `order.status`ni to'g'ridan-to'g'ri o'zgartirmaydi.

## 8. Driver Profile, Vehicles & Location ✅ (Phase 8)

To'liq amalga oshirilgan (`backend/app/api/v1/driver.py`, `driver_vehicles.py`). Faqat
`role=DRIVER` (`require_role`); `require_approved_driver` esa yetkazishga aloqador amallar uchun
(hozircha faqat AVAILABLE bo'lish sharti sifatida ishlatiladi, §3 pastda).

| Method | Endpoint | Tavsif |
|---|---|---|
| GET | `/driver/profile` | O'z profili (`full_name, phone, license_number, verification_status, status, rating, total_deliveries, acceptance_rate`) |
| PUT | `/driver/profile` | Faqat `license_number` tahrirlanadi |
| POST | `/driver/status` | `{"status": "AVAILABLE"\|"OFFLINE"}` — faqat shu ikkisi to'g'ridan-to'g'ri o'rnatiladi (`BUSY`/`ON_DELIVERY` — delivery lifecycle o'zi belgilaydi). `AVAILABLE` uchun `verification_status == APPROVED` **va kamida bitta faol, hujjatlari amal qiladigan transport** shart (Phase 13 spec §86, aks holda `NO_ACTIVE_VEHICLE`); `BUSY`/`ON_DELIVERY`dan `OFFLINE`ga o'tish `DRIVER_HAS_ACTIVE_DELIVERY` bilan rad etiladi |
| POST | `/driver/status/online` / `/driver/status/offline` | (Phase 13) `POST /driver/status`ning qulaylik uchun ikkita alohida yo'li — xatti-harakati bir xil, faqat body kerak emas. Bu loyihada "ONLINE" har doim `DriverStatus.AVAILABLE`ning o'zi (`DriverStatus` 5 holatga kengaytirilmagan — `docs/database.md` §16.1) |
| POST | `/driver/location` | `{"latitude", "longitude", "accuracy?", "speed?", "heading?"}` — `OFFLINE`da rad etiladi (`LOCATION_NOT_ALLOWED`), sukut bo'yicha 3 soniyada 1 marta cheklangan, endi `DRIVER_LOCATION_UPDATE_SECONDS` orqali sozlanadigan (`LOCATION_RATE_LIMIT`, §67). `accuracy` (Phase 13, metrda) faqat ko'rsatish uchun, matchingga ta'sir qilmaydi |
| GET | `/driver/dashboard` | `status, rating, total_deliveries, today_deliveries, today_earnings, pending_offers, current_delivery_id` |
| GET | `/driver/earnings` | `today_earnings, weekly_earnings, monthly_earnings, total_earnings, completed_deliveries` |
| POST | `/driver/vehicles` | Transport qo'shish — `driver_id` client'dan qabul qilinmaydi |
| GET | `/driver/vehicles` / `GET/PUT/DELETE /driver/vehicles/{id}` | O'z transportlari — egalik tekshiriladi |
| POST/GET/DELETE | `/driver/vehicles/{id}/documents(/{document_id})` | Hujjat yuklash/ro'yxat/o'chirish. Muddati o'tgan hujjat borligi matching paytida tekshiriladi (`VehicleRepository.has_expired_document`) — `vehicles.is_active`ni avtomatik o'zgartirmaydi |

**Location arxitekturasi** (`LocationService`) — har bir yangilanish ikki joyga yoziladi:
Postgres `driver_locations` (breadcrumb tarix) + `driver_profiles.current_location` (PostGIS,
matching shu ustundan o'qiydi), va Redis `driver:location:{driver_id}` (tez o'qish uchun cache —
buyer tracking, §9, shu yerdan o'qiydi). Bu Redis GEO'ga o'tish uchun tayyor "seam" (spec §11).

## 9. Delivery / Driver Matching ✅ (Phase 8)

To'liq amalga oshirilgan (`backend/app/api/v1/driver_offers.py`, `driver_deliveries.py`,
`buyer_orders.py`). `delivery_requests` yozuvi checkout paytida `AGROSOTIB_DRIVER` tanlanganda
allaqachon `status=SEARCHING` bilan yaratiladi (§6); haqiqiy qidiruv farmer `/farmer/orders/{id}/ready`
chaqirganda boshlanadi (`docs/business-logic.md` §12).

| Method | Endpoint | Tavsif |
|---|---|---|
| GET | `/driver/offers` | O'z takliflari — filter: `status`; pagination. Har biri "job card" — pickup/destination, masofa, yuk og'irligi, narx, **`driver_earning`/`estimated_arrival_minutes`** (Phase 13, driverning o'z ulushi — to'liq narx emas, `docs/database.md` §16.4), `expires_at` |
| POST | `/driver/offers/{offer_id}/accept` | Qabul qilish — row lock bilan race-condition himoyalangan (§7 pastda). Ixtiyoriy `Idempotency-Key` header (Phase 13) — bir xil key bilan qayta yuborilgan so'rov xatoga emas, mavjud tayinlovga qaytadi. Minutiga `driver_offer_accept_rate_limit_per_minute` bilan cheklangan |
| POST | `/driver/offers/{offer_id}/reject` | `{"reason": "LOW_PRICE"\|"TOO_FAR"\|"HEAVY_CARGO"\|"WRONG_ROUTE"\|"BUSY"\|"OTHER"}` — batch bo'shab qolsa darhol qayta qidiruv boshlanadi. Rad etilganda driver `driver_reject_cooldown_seconds` davomida **hech qanday** yangi taklif olmaydi (Phase 13, `docs/database.md` §16.2). Minutiga `driver_offer_reject_rate_limit_per_minute` bilan cheklangan |
| GET | `/driver/current-delivery` | Joriy faol tayinlov (yo'q bo'lsa `null`) |
| POST | `/driver/deliveries/{id}/arrived` | `ASSIGNED → DRIVER_ARRIVED` |
| POST | `/driver/deliveries/{id}/pickup` | `DRIVER_ARRIVED → PICKED_UP` |
| POST | `/driver/deliveries/{id}/start` | `PICKED_UP → IN_TRANSIT` — buyerga 4-6 xonali yetkazib berish kodini generatsiya qilib yuboradi (faqat hash saqlanadi) |
| POST | `/driver/deliveries/{id}/complete` | `{"delivery_code": "..."}` — kod noto'g'ri bo'lsa `INVALID_DELIVERY_CODE`, urinishlar tugasa `DELIVERY_CODE_ATTEMPTS_EXCEEDED` (429). To'g'ri bo'lsa: `IN_TRANSIT → DELIVERED`, order `COMPLETED`, driver `AVAILABLE`, `DRIVER_PAYOUT` tranzaksiyasi yoziladi |
| POST | `/driver/deliveries/{id}/cancel` | `{"reason": "VEHICLE_PROBLEM"\|"EMERGENCY"\|"WRONG_CARGO"\|"CUSTOMER_UNAVAILABLE"\|"OTHER"}` — faqat `ASSIGNED`/`DRIVER_ARRIVED`dan; delivery `SEARCHING`ga qaytadi va darhol qayta matching boshlanadi |
| GET | `/buyer/orders/{order_id}/driver-location` | Buyer uchun live tracking — faqat driver tayinlangan va delivery faol bo'lganda ma'lumot qaytaradi (§46), aks holda `null` |

**Matching algoritmi** (`DriverMatchingService.find_and_offer`) — `DRIVER_SEARCH_RADII` (5/10/20/30
km) bo'yicha kengaytiruvchi qidiruv, har radiusda birinchi topilgan mos to'plam ishlatiladi (§16);
mosligi: `user.is_active`, `verification_status=APPROVED`, `status=AVAILABLE`, faol+yetarli
sig'imli+hujjatlari amal qiladigan transport, joylashuv ma'lum. Topilgan nomzodlar
`distance*0.45 + rating*0.20 + acceptance*0.15 + vehicle_match*0.10 + idle_time*0.10` bo'yicha
saralanadi (past ball — yaxshi, og'irliklar config orqali, §17-18) va eng yaxshi
`DRIVER_OFFERS_BATCH_SIZE` (3-5) taga taklif yuboriladi — har biriga `NEW_DRIVER_JOB` notification
+ `/ws/driver` orqali `NEW_OFFER` event. Hech kim topilmasa `delivery_requests.status` `SEARCHING`da
qoladi, `search_attempts` oshiriladi (§49) — periodik qayta urinish `jobs.driver_search_retry`
background job orqali (§10 pastda).

**Race condition** (spec §23) — `accept()` avval `DeliveryRequestRepository.lock()`
(`SELECT ... FOR UPDATE`) bilan qatorni qulflaydi, so'ng statusni qayta tekshiradi; allaqachon
`ASSIGNED` bo'lsa `409 DELIVERY_ALREADY_ASSIGNED`. G'olib bo'lgan taklif qolgan barcha `SENT`
takliflarni `CANCELLED` qiladi va tegishli driverlarga `/ws/driver` orqali `OFFER_CANCELLED` event
yuboriladi.

**WebSocket** — driver-specific events (`NEW_DRIVER_OFFER`, `OFFER_CANCELLED`, `OFFER_EXPIRED`) are
now delivered over the generic `GET /api/v1/ws` endpoint's `driver:{id}` channel — see §11 for the
full realtime architecture. `GET /api/v1/ws/driver` (Phase 8's original driver-only endpoint) still
works unchanged for the existing driver frontend.

**Background jobs** (`app/jobs/tasks.py`, Celery — `app/core/celery_app.py`) — `offer_expiration_job`
(SENT takliflarni `DRIVER_OFFER_TIMEOUT_SECONDS` dan keyin `EXPIRED` qiladi + qayta qidiradi, har bir
muddati tugagan taklif uchun `OFFER_EXPIRED` realtime event yuboradi), `driver_search_retry_job` (hali
`SEARCHING` bo'lgan so'rovlarni `DRIVER_SEARCH_RETRY_SECONDS` oralig'ida qayta qidiradi,
`DRIVER_SEARCH_MAX_ATTEMPTS`gacha). §11da to'rtta yangi job qo'shildi: `outbox_processor`,
`delivery_sla_check`, `delivery_reminders`, va kengaytirilgan `location_cleanup`. Arxitektura tayyor —
worker ishga tushirilmagan (Redis/Postgres yo'q muhitda, boshqa fon vazifalar kabi).

## 10. Ratings ✅ (Phase 8)

To'liq amalga oshirilgan (`backend/app/api/v1/ratings.py`).

| Method | Endpoint | Tavsif |
|---|---|---|
| GET | `/ratings/ratable/{order_id}` | Buyer shu order uchun kimni baholay olishini ko'rsatadi (`FARMER`/`DRIVER`, `already_rated`) — order `COMPLETED` bo'lmaguncha bo'sh ro'yxat |
| POST | `/ratings` | `{"order_id", "target": "FARMER"\|"DRIVER", "rating": 1-5, "review?"}` — `to_user_id` client'dan qabul qilinmaydi, order ishtirokchisi ekanligi serverda tekshiriladi. Baholangan tomonning `rating`i avtomatik qayta hisoblanadi |

Favorites (farmer/product) — §4 (Buyer) ga qarang.

## 11. Realtime Tracking & Notification Engine ✅ (Phase 9)

To'liq amalga oshirilgan (`backend/app/api/v1/ws.py`, `notifications.py`,
`notification_preferences.py`, `devices.py`, `events.py`, `tracking.py`). Har bir order status
o'zgarishi (`OrderStatusService.transition()`) endi bitta transaction ichida `order_events` (audit
log) + `outbox_events` (durable fan-out) yozadi va commit bo'lgach WebSocket orqali push qiladi —
to'liq oqim `docs/database.md` §12 va `docs/business-logic.md` §12da.

**WebSocket:**

| Method | Endpoint | Auth | Tavsif |
|---|---|---|---|
| WS | `/ws?token=<access_token>&channels=order:<id>,...` | Bearer (query param) | Generic realtime endpoint — istalgan rol. Ulanganda avtomatik `user:{own_id}` kanaliga obuna bo'ladi; `channels` query param yoki ulangandan keyin `{"action":"subscribe"\|"unsubscribe","channel":"..."}` JSON xabari orqali `order:{id}`/`delivery:{id}`/`driver:{id}` kanallariga obuna so'raladi — har biri `WebSocketService.can_subscribe()` orqali tekshiriladi (buyer/farmer/driver faqat o'z orderiga, admin — hammasiga) |
| WS | `/ws/driver?token=<access_token>` | Bearer (query param), DRIVER | Phase 8'ning driver-only endpointi — `driver:{own_id}` kanaliga obuna bo'lishning ekvivalenti, mavjud driver frontend uchun o'zgarishsiz qoldirilgan |

Kanallar: `user:{user_id}` (`ORDER_STATUS_CHANGED` — istalgan o'z orderim uchun, `NOTIFICATION_CREATED`),
`order:{order_id}` / `delivery:{delivery_id}` (`ORDER_STATUS_CHANGED`), `driver:{driver_id}`
(`NEW_DRIVER_OFFER`, `OFFER_CANCELLED`, `OFFER_EXPIRED`, `DELIVERY_REMINDER`). Bitta process ichidagi
in-memory registry (`app/core/ws_manager.py::ConnectionManager`) — ko'p instance'ga scale qilish uchun
Redis pub/sub'ga almashtiriladigan alohida joy (spec §2, dokumentlashtirilgan, amalga oshirilmagan).

**Notifications:**

| Method | Endpoint | Auth | Tavsif |
|---|---|---|---|
| GET | `/notifications` | Bearer | O'z bildirishnomalari — filter: `is_read`, `type`; pagination |
| GET | `/notifications/unread-count` | Bearer | `{"count": N}` |
| POST | `/notifications/{id}/read` | Bearer | Bittasini o'qilgan deb belgilash — egalik tekshiriladi (404 boshqa userniki bo'lsa) |
| POST | `/notifications/read-all` | Bearer | Barchasini o'qilgan deb belgilash |
| DELETE | `/notifications/{id}` | Bearer | O'chirish — egalik tekshiriladi |
| GET | `/notification-preferences` | Bearer | `{in_app, push, sms, email, telegram}` — default: in_app/push/email=true, sms/telegram=false |
| PUT | `/notification-preferences` | Bearer | Faqat yuborilgan maydonlar yangilanadi (partial update) |
| POST | `/devices` | Bearer | Push device tokenini ro'yxatdan o'tkazish — bir xil token qayta yuborilsa reaktivatsiya qilinadi (dublikat yaratilmaydi) |
| GET | `/devices` | Bearer | O'z faol qurilmalari |
| DELETE | `/devices/{id}` | Bearer | Qurilmani bekor qilish (logout) — o'chirilmaydi, `is_active=false` |

**Event catch-up (spec §55-56):**

| Method | Endpoint | Auth | Tavsif |
|---|---|---|---|
| GET | `/orders/{order_id}/events?after=<iso_timestamp>` | Bearer | Bitta order uchun yo'qolgan eventlarni tiklash — order ishtirokchisi (buyer/farmer/assigned driver) yoki admin bo'lishi kerak, aks holda 403 |
| GET | `/events?after_id=<event_id>` | BUYER/FARMER/ADMIN | Cursor-based feed — faqat chaqiruvchining o'z orderlari (admin uchun cheklovsiz); bu global emas, IDOR himoyasi uchun har doim scoped |
| GET | `/admin/events/failed` | ADMIN | Maksimal urinishdan o'tgan (dead-letter) outbox eventlar — `Page[FailedOutboxEventRead]` |
| GET | `/admin/realtime` | ADMIN | Dashboard xulosasi: `active_orders, active_deliveries, drivers_online, drivers_busy, searching_deliveries, failed_events` — polling-based (§9'dagi buyer tracking bilan bir xil yondashuv) |

**Notification turlari** (`app/models/enums.py::NotificationType`) — buyer: `ORDER_CREATED/
CONFIRMED/CANCELLED/READY/COMPLETED`, `DRIVER_SEARCHING/ASSIGNED/ARRIVED`, `ORDER_PICKED_UP/
IN_TRANSIT/DELIVERED`, `PAYMENT_SUCCESS/FAILED`; farmer: `NEW_ORDER`, `FARMER_ACCEPTED`,
`ORDER_CANCELLED`, driver-lifecycle turlari; driver: `NEW_DRIVER_JOB`, `JOB_CANCELLED/UPDATED`,
`DELIVERY_REMINDER`. `DELIVERY_DELAY_WARNING` (admin-facing SLA breach signal) alohida.

**Provider abstraction** (spec §30-31, `app/services/notification_providers.py`) — `NotificationProvider`
Protocol + `InAppNotificationProvider` (real, DB yozadi), `PushNotificationProvider`/
`SmsNotificationProvider`/`EmailNotificationProvider`/`TelegramNotificationProvider` (mock/log-only,
`should_fail` injection nuqtasi bilan — retry/dead-letter testlanadi). Outbox worker har bir eventni
foydalanuvchining yoqilgan kanallariga (`notification_preferences`) fan-out qiladi.

**Background jobs (yangi to'rttasi):** `jobs.outbox_processor` (PENDING outbox qatorlarni
claim/process/retry, backoff 30/60/120/300s, `OUTBOX_MAX_ATTEMPTS`dan keyin `FAILED`),
`jobs.delivery_sla_check` (`ASSIGNED`/`DRIVER_ARRIVED`/`PICKED_UP`/`IN_TRANSIT` bosqichida juda uzoq
turgan yetkazishlar uchun `DELIVERY_DELAY_WARNING`), `jobs.delivery_reminders` (haydovchiga
harakatni davom ettirish haqida eslatma), `jobs.location_cleanup` (endi ikkala breadcrumb jadvalini
ham tozalaydi — `driver_locations` + yangi `driver_location_history`).

**ETA/Map** — `EtaService` (`app/services/eta_service.py`) `SimpleRoutingProvider` ustidan yupqa
qatlam, `LOCATION_STALE_SECONDS`dan eski fixni "stale" deb belgilaydi. `MapProvider` interfeysi +
`OsmMapProvider` (`app/services/map_service.py`) — OpenStreetMap tile URL shablon + pickup/
destination/driver markerlar; frontend'da haqiqiy xarita render qilish Phase 11 (Maps) doirasida.

## 12. Driver/Delivery Admin (alohida protected, `/api/v1/admin/...`) ✅ (Phase 8)

Farmer va buyer moderatsiyasi — §3/§4 ga qarang. Driver moderatsiyasi va delivery monitoring
✅ (Phase 8, `backend/app/api/v1/admin_drivers.py`). Realtime dashboard (`GET /admin/realtime`) va
dead-letter event ro'yxati (`GET /admin/events/failed`) ✅ (Phase 9) — §11ga qarang. Generic
foydalanuvchi/buyurtma boshqaruvi, dashboard, moliyaviy sozlamalar va h.k. — hammasi endi ✅
(Phase 11) — §15ga qarang (bu yerdagi jadval faqat Phase 8'ning driver-o'ziga xos qismi).

| Method | Endpoint | Tavsif |
|---|---|---|
| GET | `/admin/drivers` | Filter: `status`, `admin_status`, `verification_status`, `min_rating`, `vehicle_type`, `created_after/before`, `search` |
| GET | `/admin/drivers/{driver_id}` | Driver tafsilotlari + `vehicles_count` |
| PATCH | `/admin/drivers/{driver_id}/verification` | `{"status": "APPROVED"\|"REJECTED", "note"}` — `admin_actions`ga yoziladi |
| PATCH | `/admin/drivers/{driver_id}/status` | Majburiy status o'zgartirish (masalan shikoyatdan keyin `OFFLINE`) |
| PATCH | `/admin/drivers/{driver_id}/suspend` | Suspend/unsuspend (Phase 11 spec §14, `admin_status`) |
| GET | `/admin/drivers/{driver_id}/deliveries` | Driverning tayinlovlar tarixi |
| GET | `/admin/drivers/{driver_id}/earnings` | Daromad xulosasi |
| GET | `/admin/drivers/vehicles/{vehicle_id}/documents` | Transport hujjatlarini ko'rish (Phase 11 spec §15) |
| PATCH | `/admin/drivers/vehicles/{vehicle_id}/activate` \| `/deactivate` | Transportni faollashtirish/o'chirish |
| GET | `/admin/deliveries` | Barcha delivery so'rovlarini kuzatish — filter: `status` (`SEARCHING`/`ASSIGNED`/.../`CANCELLED`) |
| GET | `/admin/deliveries/{id}/candidate-drivers` | Qayta tayinlash uchun mos haydovchilar (Phase 11 spec §24) |
| POST | `/admin/deliveries/{id}/reassign` | `{new_driver_id, reason?}` — boshqa haydovchiga qayta tayinlash |

## 13. Xavfsizlik qatlami ✅ (Phase 3, Phase 11 bilan kengaytirilgan)

- **Auth:** `Authorization: Bearer <access_token>` — `app/core/dependencies.py::get_current_user` tokenni tekshiradi, `require_role(*roles)` esa rolega qarab 403 qaytaradi. Har bir endpoint FastAPI dependency orqali himoyalanadi (masalan `Depends(require_role(UserRole.FARMER))`)
- Admin endpointlar `require_permission(*codes)`/`require_role(UserRole.ADMIN)` orqali himoyalanadi — Phase 11'dan beri ikkinchisi ham qabul qilinadi ("legacy grandfather", to'liq huquq), lekin yangi `/admin/auth/login` orqali kirgan `AdminUser` uchun granular permission tekshiruvi ishlaydi (§15.1). Har ikkala yo'l ham `admin_actions`/`audit_logs`ga yoziladi
- **Rate limiting:** Redis-based `RateLimitService` (`app/services/rate_limit_service.py`) — OTP send (3/daqiqa, 10/soat, telefon bo'yicha + IP bo'yicha) uchun ishlatiladi, boshqa endpointlar uchun qayta ishlatiladigan
- **Middleware:** CORS, `TrustedHostMiddleware` (`ALLOWED_HOSTS`), xavfsizlik headerlari (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`), so'rov hajmi limiti (`MAX_REQUEST_BODY_BYTES`) — `app/core/middleware.py`
- Fayl yuklash endpointlari (rasm, hujjat): hajm va tur cheklovi, S3 presigned URL orqali to'g'ridan-to'g'ri yuklash tavsiya etiladi (Phase 4+)

## 14. Payment, Wallet, Refund, Payout & Admin Finance ✅ (Phase 10)

To'liq amalga oshirilgan (`backend/app/api/v1/webhooks.py`, `wallets.py`, `payouts.py`,
`refunds.py`, `transactions.py`, `payments.py`, `admin_finance.py`). To'lov muvaffaqiyatli
bo'lganda ledger/wallet yozuvlari qanday hosil bo'lishi — `docs/business-logic.md` §13,
`docs/database.md` §13.

**Webhook:**

| Method | Endpoint | Auth | Tavsif |
|---|---|---|---|
| POST | `/payments/webhook/{provider}` | Yo'q (HMAC imzo) | Provider'dan kelgan to'lov holati yangilanishi. `X-Signature`/`X-Timestamp` headerlari orqali HMAC-SHA256 tekshiriladi (`webhook_timestamp_tolerance_seconds`=300s ichida); `(provider, event_id)` bo'yicha dublikat bo'lsa ham har doim `200` qaytaradi (provider qayta-qayta urinmasin uchun) |

**Farmer/Driver moliyaviy endpointlar:**

| Method | Endpoint | Auth | Tavsif |
|---|---|---|---|
| GET | `/farmer/wallet` | FARMER | `{available_balance, pending_balance, currency}` — faqat o'z profili orqali aniqlanadi, `wallet_id` client'dan qabul qilinmaydi |
| GET | `/farmer/transactions` | FARMER | O'z ledger tarixi (`financial_transactions`, `account_for()` orqali scoped); pagination |
| POST | `/farmer/payouts` | FARMER | `{"amount", "destination"}` — `MIN_PAYOUT_AMOUNT`dan kam bo'lmasligi, `available_balance`dan oshmasligi kerak; rate-limited (`PAYOUT_RATE_LIMIT_PER_MINUTE`) |
| GET | `/farmer/payouts` | FARMER | O'z payout tarixi; pagination |
| GET | `/driver/wallet` | DRIVER | Xuddi farmer'nikiga o'xshash, driver profiliga scoped |
| GET | `/driver/transactions` | DRIVER | O'z ledger tarixi |
| POST | `/driver/payouts` | DRIVER | Farmer'nikiga o'xshash |
| GET | `/driver/payouts` | DRIVER | O'z payout tarixi |

**Buyer refund:**

| Method | Endpoint | Auth | Tavsif |
|---|---|---|---|
| POST | `/buyer/orders/{order_id}/refund-request` | BUYER | `{"reason", "amount"?, "order_item_id"?, "note"?}` — `amount` berilmasa to'liq refund; qolgan refund qilinadigan summadan oshsa `REFUND_AMOUNT_EXCEEDS_PAID`; rate-limited (`REFUND_RATE_LIMIT_PER_MINUTE`) |
| GET | `/buyer/refunds` | BUYER | O'z refund so'rovlari tarixi. **Ataylab** `/buyer/orders` prefiksi ostida emas — `GET /buyer/orders/{order_id}` route'i bilan to'qnashmasligi uchun (`order_id: UUID` tipidagi path `"refunds"` literalini avval qamrab olib 422 qaytargan bo'lardi) |

**Admin moliya:**

| Method | Endpoint | Auth | Tavsif |
|---|---|---|---|
| GET | `/admin/payments` | ADMIN | Barcha to'lovlar — filter: `status`, `buyer_id`, `date_from/to`; pagination |
| GET | `/admin/payments/{payment_id}/attempts` | ADMIN | Shu to'lovning barcha urinishlar tarixi (`payment_attempts`) |
| GET | `/admin/wallets` | ADMIN | Barcha walletlar — filter: `owner_type`; pagination |
| GET | `/admin/wallets/{wallet_id}` | ADMIN | Bitta wallet tafsiloti |
| GET | `/admin/payouts` | ADMIN | Barcha payoutlar — filter: `status`, `owner_type`; pagination |
| POST | `/admin/payouts/{id}/complete` | ADMIN | Payout'ni yakunlangan deb belgilash (summasi so'rov paytida allaqachon yechilgan) |
| POST | `/admin/payouts/{id}/fail` | ADMIN | `{"reason"}` — yechilgan summani `available_balance`ga qaytaradi + qarama-qarshi ledger yozuvi |
| GET | `/admin/refunds` | ADMIN | Barcha refund so'rovlari — filter: `status`; pagination |
| POST | `/admin/refunds/{id}/approve` | ADMIN | Tasdiqlaydi va darhol provider orqali qayta ishlaydi (`_process()`) |
| POST | `/admin/refunds/{id}/reject` | ADMIN | `{"admin_note"?}` — rad etadi, hech qanday pul harakati yo'q |
| GET | `/admin/transactions` | ADMIN | Barcha ledger yozuvlari — filter: `type`, `reference_type/id`, `date_from/to`; pagination (foydalanuvchi scope'i yo'q, to'liq ko'rinish) |
| GET | `/admin/finance/dashboard` | ADMIN | `{gmv, platform_revenue, farmer_earnings_total, driver_earnings_total, pending_payouts, completed_payouts, total_refunds, failed_payments_count}` — `date_from`/`date_to` filter bilan |
| POST | `/admin/finance/reconcile/{payment_id}` | ADMIN | Provider'dagi haqiqiy holatni bizning DB bilan solishtiradi, mos kelmasa `financial_audit_logs`ga yozadi |
| GET | `/admin/finance/reconcile/order/{order_id}` | ADMIN | Shu order uchun ledger balans invariantini tekshiradi (`sum(BUYER_PAYMENT) == sum(FARMER_EARNING)+sum(DRIVER_EARNING)+sum(PLATFORM_COMMISSION)`) |

**Rate limiting** (Redis-based, `RateLimitService` bilan bir xil naqsh, §13) — to'lov 5/daqiqa,
refund 3/daqiqa, payout 3/daqiqa (buyer_id/farmer_id/driver_id bo'yicha), oshib ketsa
`429 PAYMENT_RATE_LIMIT`/`REFUND_RATE_LIMIT`/`PAYOUT_RATE_LIMIT`.

**Xavfsizlik:** karta raqami/CVV hech qachon so'rov/javob body'sida yoki DBda saqlanmaydi — faqat
provider tokeni (`provider_payment_id`). To'lov summasi hech qachon client'dan qabul qilinmaydi —
har doim `order.total_amount`dan backend hisoblaydi (invariant #20, §29). Har bir moliyaviy
endpoint faqat chaqiruvchining o'z profili orqali scoped (`account_for()`,
`docs/business-logic.md` §13.1) — `wallet_id`/`payout_id`/boshqa userning ID'si so'rov paramida
qabul qilinmaydi.

## 15. Admin Panel, RBAC & Platform Management ✅ (Phase 11)

To'liq amalga oshirilgan. Arxitektura tafsiloti: `docs/database.md` §14, `docs/business-logic.md`
§14. Barcha yangi endpointlar `require_permission(*codes)` orqali himoyalanadi — quyidagi
jadvallarda har bir qator o'z permission kodi bilan ko'rsatilgan.

### 15.1 Admin autentifikatsiya (`/admin/auth/*`, permission talab qilinmaydi — login o'zi)

| Method | Endpoint | Tavsif |
|---|---|---|
| POST | `/admin/auth/login` | `{email, password}` — rate-limited (5/daqiqa IP+email bo'yicha) + brute-force lockout (5 xato → vaqtincha bloklash) |
| POST | `/admin/auth/refresh` | Refresh token rotatsiyasi |
| POST | `/admin/auth/logout` | Bitta sessiyani bekor qilish |
| POST | `/admin/auth/logout-all` | Barcha sessiyalarni bekor qilish |
| GET | `/admin/auth/me` | Joriy admin identifikatsiyasi — `is_legacy: true` bo'lsa eski `User(role=ADMIN)` token orqali kirilgan |
| GET | `/admin/roles` | Barcha rollar + har birining permission ro'yxati |
| POST | `/admin/admin-users` | `admin_users.manage` — yangi admin hisobi yaratish (spec §4, majburiy audit log) |
| GET | `/admin/admin-users` | `admin_users.manage` — admin hisoblari ro'yxati |

### 15.2 Dashboard, foydalanuvchilar, qidiruv

| Method | Endpoint | Permission | Tavsif |
|---|---|---|---|
| GET | `/admin/dashboard` | `dashboard.read` | Umumiy statistika kartochkalari (spec §5) |
| GET | `/admin/users` | `users.read` | Har qanday rol — filter: `role`, `status`, `search`, `created_after/before` |
| GET | `/admin/users/{id}` | `users.read` | Profil + orders/payments/ratings soni |
| PATCH | `/admin/users/{id}/status` | `users.block` | `{status: ACTIVE\|BLOCKED\|SUSPENDED, reason?}` — audit log majburiy |
| GET | `/admin/search?q=` | `search.read` | Users/orders/products/farmers/drivers/payments bo'yicha global qidiruv |

### 15.3 Kategoriya va mahsulot moderatsiyasi

| Method | Endpoint | Permission | Tavsif |
|---|---|---|---|
| GET/POST | `/admin/categories` | `categories.manage` | Ro'yxat (nofaollarni ham) / yaratish (`parent_id` bilan nested) |
| PATCH/DELETE | `/admin/categories/{id}` | `categories.manage` | Yangilash (cycle-check bilan) / o'chirish (faqat bo'sh bo'lsa) |
| GET | `/admin/products` | `products.read` | Filter: `moderation_status`, `status`, `search` |
| GET | `/admin/products/{id}` | `products.read` | Mahsulot tafsiloti |
| PATCH | `/admin/products/{id}/moderation` | `products.moderate` | `{status: APPROVED\|REJECTED\|SUSPENDED, rejection_reason?}` — audit log |

### 15.4 Buyurtma boshqaruvi

| Method | Endpoint | Permission | Tavsif |
|---|---|---|---|
| GET | `/admin/orders` | `orders.read` | Filter: `status`, `buyer_id`, `farmer_id`, `payment_status`, `delivery_status`, `date_from/to`, `search` (order_number) |
| GET | `/admin/orders/{id}` | `orders.read` | To'liq tafsilot — buyer/farmer/items/delivery/payment/timeline |
| POST | `/admin/orders/{id}/cancel` | `orders.cancel` | Faqat state machine ruxsat bergan holatlardan (invariant #16/#22 bilan bir xil chegara); avtomatik to'liq refund so'raladi |

### 15.5 Analitika (`date_from`/`date_to` — standart 30 kun)

| Method | Endpoint | Tavsif |
|---|---|---|
| GET | `/admin/analytics/sales` | Kunlik orders/GMV/AOV, umumiy revenue |
| GET | `/admin/analytics/users` | Yangi/qaytgan foydalanuvchilar, rol bo'yicha |
| GET | `/admin/analytics/drivers` | Online/busy/offline, yakunlangan yetkazishlar, cancellation rate, utilization |
| GET | `/admin/analytics/farmers?farmer_id=` | Bitta fermer metrikasi (berilsa) yoki top-revenue reyting |
| GET | `/admin/analytics/products` | Top mahsulotlar (daromad/miqdor bo'yicha), top kategoriyalar |
| GET | `/admin/analytics/logistics` | O'rtacha tayinlash/olib ketish/yetkazish vaqti, masofa, utilization |
| GET | `/admin/analytics/funnel` | Ro'yxatdan o'tish → xaridor → buyurtma → to'lov → yakunlash → qayta buyurtma konversiyasi |
| GET | `/admin/analytics/retention?cohort_date=` | D1/D7/D30 asosiy cohort hisob-kitobi |

Barchasi `analytics.read` talab qiladi.

### 15.6 Moliyaviy hisobotlar va eksport

| Method | Endpoint | Permission | Tavsif |
|---|---|---|---|
| GET | `/admin/reports/finance` | `reports.read` | GMV, revenue, komissiya, delivery revenue, farmer/driver earnings, refunds, payouts |
| POST | `/admin/reports/export` | `export.run` | `{report_type, format: CSV\|XLSX, date_from?, date_to?}` — fon vazifasi orqali (202 Accepted) |
| GET | `/admin/reports/export` | `export.run` | O'z eksport so'rovlari tarixi |
| GET | `/admin/reports/export/{id}` | `export.run` | Eksport holati (`PENDING`→`READY`/`FAILED`, `file_url`) |

`report_type` — `orders`/`payments`/`transactions`/`payouts`/`deliveries`/`users`dan biri.

### 15.7 Qo'llab-quvvatlash (support tickets)

| Method | Endpoint | Auth | Tavsif |
|---|---|---|---|
| POST | `/support/tickets` | Har qanday login qilgan user | `{category, subject, description, priority?}` |
| GET | `/support/tickets` | Har qanday login qilgan user | O'z ticketlari |
| GET | `/support/tickets/{id}` | Egasi | Ticket + xabarlar tarixi |
| POST | `/support/tickets/{id}/messages` | Egasi | Javob yozish — RESOLVED ticketni qayta ochadi |
| GET | `/admin/support` | `support.read` | Filter: `status`, `priority`, `assigned_admin_id` |
| GET | `/admin/support/{id}` | `support.read` | Tafsilot |
| POST | `/admin/support/{id}/reply` | `support.manage` | Javob — OPEN ticketni IN_PROGRESS qiladi, foydalanuvchiga `SUPPORT_REPLY` bildirishnoma |
| PATCH | `/admin/support/{id}/status` \| `/priority` \| `/assign` | `support.manage` | Holat/muhimlik/mas'ul admin o'zgartirish |

### 15.8 Audit log, sozlamalar va tizim

| Method | Endpoint | Permission | Tavsif |
|---|---|---|---|
| GET | `/admin/audit-logs` | `audit_logs.read` | Filter: `admin_id`, `action`, `entity_type`, `entity_id`, `date_from/to` |
| GET | `/admin/settings` | `settings.manage` | Barcha platform sozlamalari |
| PATCH | `/admin/settings/{key}` | `settings.manage` | Qiymatni yangilash — kritik kalitlar (`commission_rate`, `driver_payout_percentage`, `min_payout_amount`) uchun audit log majburiy |
| GET | `/admin/settings/flags` | `feature_flags.manage` | Barcha feature flag'lar (`MAINTENANCE_MODE` shular qatorida) |
| PATCH | `/admin/settings/flags/{key}` | `feature_flags.manage` | Yoqish/o'chirish — audit log majburiy |
| GET | `/admin/system` | `system.read` | DB/Redis/Celery worker/storage holati + WebSocket ulanishlar soni + failed jobs/events soni |
| GET | `/admin/system/jobs` | `system.read` | Fon vazifalari ishga tushish tarixi — filter: `status` |
| POST | `/admin/system/jobs/{id}/retry` | `system.manage` | Muvaffaqiyatsiz vazifani qayta navbatga qo'yish |
| POST | `/admin/events/failed/{id}/retry` | `system.manage` | Dead-letter outbox hodisasini PENDING'ga qaytarish (Phase 9'ning `/admin/events/failed`iga qo'shimcha) |
| POST | `/admin/events/failed/{id}/resolve` | `system.manage` | Qayta urinmasdan tan olish |

### 15.9 Fermer hujjatlari

| Method | Endpoint | Auth | Tavsif |
|---|---|---|---|
| POST/GET | `/farmer/documents` | Fermer (o'zi) | Hujjat yuklash (`file_url` — oldindan boshqa joyga yuklangan) / ro'yxat |
| DELETE | `/farmer/documents/{id}` | Fermer (o'zi) | O'chirish |
| GET | `/admin/farmers/{id}/documents` | `farmers.read` | Bitta fermerning hujjatlari |
| GET | `/admin/farmers/documents/expiring?days=30` | `farmers.read` | Muddati tugayotgan hujjatlar (standart 30 kun) |

### 15.10 Xavfsizlik va muvofiqlik

- **Ikki token oilasi** — `access`/`refresh` (marketplace, telefon+OTP) va `admin_access`/
  `admin_refresh` (back-office, email+parol) hech qachon almashtirilmaydi (`decode_token`ning
  `expected_type` tekshiruvi); `get_current_admin_principal` ikkalasini ham qabul qiladigan
  YAGONA joy, chunki bu yerda token turiga qarab tarmoqlanish kerak (`docs/database.md` §14.1).
- **Legacy grandfather** — eski `User(role=ADMIN)` token har doim to'liq huquqqa ega (Phase
  4-10'dagi xatti-harakat o'zgarmagan); yangi `AdminUser` uchun esa granular permission
  tekshiriladi.
- **Maintenance mode** — `MAINTENANCE_MODE` feature flag yoqilganda `/health` va `/admin/*`dan
  boshqa BARCHA endpoint `503 MAINTENANCE_MODE` qaytaradi (spec §58); admin panel ishlashda
  davom etadi.
- Har bir kritik/moderatsiya/status-o'zgartirish amali `audit_logs`ga yoziladi
  (`old_value`/`new_value`/`ip_address`/`user_agent` bilan) — §14.4.

## 16. Marketplace, Search, Cart & Checkout Engine ✅ (Phase 12)

Cart/checkout API (`/buyer/cart/*`, `/buyer/checkout`, `/buyer/orders/*`,
`/buyer/order-groups/*`) allaqachon Phase 6/7'da to'liq amalga oshirilgan va
o'zgarmagan (`docs/database.md` §15). Bu bo'lim faqat shu bosqichda haqiqatan
qo'shilgan yangi endpointlarni hujjatlashtiradi.

### 16.1 Marketplace (`/marketplace/*`) — mavjud servislarning alias'i

`GET /products`, `GET /products/{slug}`, `GET /categories`, `GET /farmers/{id}`
Phase 4/6'dan beri ishlaydi va o'zgarmagan. `/marketplace/*` xuddi shu
servis metodlarini chaqiradigan yupqa qatlam — spec §54'ning aniq
yo'llariga mos kelish uchun, ikkinchi biznes-logika emas.

| Method | Endpoint | Auth | Tavsif |
|---|---|---|---|
| GET | `/marketplace/products` | Yo'q (buyer token bo'lsa ixtiyoriy) | `GET /products` bilan bir xil filtr/sort; buyer token bo'lsa qidiruv tarixiga yoziladi |
| GET | `/marketplace/products/{id}` | Yo'q | `{slug}` emas, `{id}` (UUID) bo'yicha qidiradi — `/products/{slug}`dan farqi shu |
| GET | `/marketplace/categories` | Yo'q | `GET /categories` bilan bir xil |
| GET | `/marketplace/search?q=` | Yo'q (buyer token bo'lsa ixtiyoriy) | `q` majburiy; relevance ranking (§16.6) |
| GET | `/marketplace/search/suggestions?q=` | Yo'q | Autocomplete — nomi `q`dan boshlanadigan mahsulotlar birinchi, `limit` (standart 8, maks 20) |
| GET | `/marketplace/farmers/{id}` | Yo'q | `GET /farmers/{id}` bilan bir xil, endi `total_products`/`total_completed_orders` bilan (§16.2) |

`GET /products`/`GET /products/search` ham xuddi shu `farmer_id` filtri va
`/products/search/suggestions` endpointiga ega bo'ldi — ikki route guruhi
bir xil `ProductSearchService`ni chaqiradi.

### 16.2 Fermer profili — kengaytirilgan

`GET /farmers/{id}` (mavjud, Phase 4) javobiga `total_products` (ACTIVE
mahsulotlar soni) va `total_completed_orders` qo'shildi (spec §13).

### 16.3 Mahsulot review'lari

| Method | Endpoint | Auth | Tavsif |
|---|---|---|---|
| GET | `/products/{product_id}/reviews` | Yo'q | Sahifalangan, jamoat uchun ochiq |
| POST | `/orders/{order_id}/items/{item_id}/review` | BUYER (o'zi) | `{"rating" (1-5), "comment"?, "images"?}` — order `COMPLETED` bo'lishi shart; bitta item — bitta review (`DUPLICATE_REVIEW`) |
| PUT | `/reviews/{id}` | BUYER (egasi) | Rating/comment/images'ni yangilash |
| DELETE | `/reviews/{id}` | BUYER (egasi) | O'chirish — `products.average_rating`/`review_count` qayta hisoblanadi |

### 16.4 Stock alert ("Notify me")

| Method | Endpoint | Auth | Tavsif |
|---|---|---|---|
| POST | `/products/{id}/stock-alerts` | BUYER | Obuna — idempotent |
| DELETE | `/products/{id}/stock-alerts` | BUYER | Obunani bekor qilish |
| GET | `/buyer/stock-alerts` | BUYER | O'z obunalar ro'yxati |

### 16.5 Qidiruv tarixi

| Method | Endpoint | Auth | Tavsif |
|---|---|---|---|
| GET | `/buyer/search-history?limit=` | BUYER | Oxirgi qidiruvlar (standart 10, maks 50) |
| DELETE | `/buyer/search-history/{id}` | BUYER (egasi) | Bitta yozuvni o'chirish |
| DELETE | `/buyer/search-history` | BUYER | Barchasini tozalash |

### 16.6 Qidiruv ranking

`q` berilgan va `sort` sukut bo'yicha (`newest`) qoldirilgan bo'lsa, natijalar
relevance bo'yicha tartiblanadi: aniq nom mosligi → nom shu bilan boshlanadi
→ nom ichida bor → kategoriya nomi mos keladi → faqat tavsifda (`ts_rank`
tie-breaker sifatida). Boshqa har qanday `sort` qiymati (`price_asc` va
h.k.) berilsa, o'sha aniq tanlov ustunlik qiladi.

### 16.7 Checkout — `/checkout/*` alias'lari va guruh to'lovi

| Method | Endpoint | Auth | Tavsif |
|---|---|---|---|
| POST | `/checkout` | BUYER | `POST /buyer/checkout` bilan bir xil (§6) — spec §56'ning aniq yo'liga mos kelish uchun |
| GET | `/checkout/{id}` | BUYER (egasi) | `GET /buyer/order-groups/{id}` bilan bir xil |
| POST | `/checkout/{id}/confirm` | BUYER (egasi) | Guruhdagi barcha to'lanmagan orderlarni bitta amalda to'laydi (quyida) |
| POST | `/buyer/order-groups/{id}/pay` | BUYER (egasi) | Xuddi shu — asosiy, kanonik yo'l; `/checkout/{id}/confirm` shunga alias |

Ikkalasi ham `PaymentService.pay_group()`ni chaqiradi: guruhdagi har bir
order uchun alohida `pay()` — allaqachon to'langanlar o'tkazib yuboriladi,
qolganlari to'lanadi. Javob — `PaymentRead[]` (bitta emas, ro'yxat), chunki
ichkarida hali ham bir nechta alohida to'lov (invariant #51).

### 16.8 Farmer — olib ketishni tasdiqlash

| Method | Endpoint | Auth | Tavsif |
|---|---|---|---|
| POST | `/farmer/orders/{id}/complete-pickup` | FARMER (egasi) | `{"pickup_code"}` — faqat `PICKUP` + `READY_FOR_PICKUP`; to'g'ri kod bo'lsa to'g'ridan-to'g'ri `COMPLETED`ga o'tkazadi |

### 16.9 Xavfsizlik

- Review — faqat o'z `COMPLETED` orderining o'ziga tegishli item'i uchun
  (`ORDER_ITEM_NOT_FOUND` boshqa buyerning itemiga urinishda — IDOR himoyasi
  sifatida ataylab, `FORBIDDEN` emas, chunki mavjudligini oshkor qilmaslik
  kerak).
- Pickup kod — faqat SHA-256 hash saqlanadi, `PICKUP_CODE_MAX_ATTEMPTS`dan
  keyin bloklanadi (Phase 8'dagi delivery_code bilan bir xil naqsh).
- Stock reservation release worker faqat hali `RESERVED` (ya'ni hali
  to'lanmagan) qatorlarni qaytaradi — allaqachon `SOLD` bo'lgan buyurtmaga
  tegmaydi, race condition yo'q (worker so'rovi `status=RESERVED` bilan
  filtrlanadi).

## 17. Driver Marketplace & Smart Dispatch Engine ✅ (Phase 13)

§8/§9 allaqachon dispatch/offer/accept/delivery-lifecycle API'sining katta
qismini qamrab olgan (Phase 8, o'zgarmagan). Bu bo'lim faqat bu bosqichda
haqiqatan qo'shilgan endpointlarni hujjatlashtiradi — to'liq arxitekturaviy
asoslash `docs/database.md` §16'da.

### 17.1 Haydovchi qidiruvi muvaffaqiyatsiz bo'lganda — qayta urinish/bekor qilish

| Method | Endpoint | Auth | Tavsif |
|---|---|---|---|
| POST | `/buyer/orders/{order_id}/retry-driver-search` | BUYER (egasi) | Faqat `DRIVER_SEARCHING` + tegishli `delivery_request.status == FAILED` bo'lganda ishlaydi (aks holda `DELIVERY_SEARCH_NOT_FAILED`) — qidiruvni `search_attempts=0` bilan qayta boshlaydi |
| POST | `/buyer/orders/{order_id}/cancel` | BUYER (egasi) | (mavjud, §6) — endi `DRIVER_SEARCHING` holatidan ham ishlaydi, lekin **faqat** qidiruv `FAILED` bo'lgandagina (invariant #57) |

### 17.2 Shikoyatlar (`complaints`) — ilk marta ishlaydigan implementatsiya

Model/schema avvalgi bosqichdan beri mavjud edi, lekin xizmat/endpoint
umuman yo'q edi (`docs/database.md` §16.7).

| Method | Endpoint | Auth | Tavsif |
|---|---|---|---|
| POST | `/buyer/complaints` | BUYER | `{"order_id", "category", "description"?}` — `created_by_user_id`/`against_user_id` client'dan qabul qilinmaydi, ikkalasi ham serverda aniqlanadi (IDOR himoyasi) |
| GET | `/buyer/complaints` | BUYER | O'z shikoyatlari ro'yxati |
| GET | `/admin/complaints` | `support.read` | Sahifalangan, `status` bo'yicha filtr |
| GET | `/admin/complaints/{id}` | `support.read` | Bitta shikoyat tafsiloti |
| PATCH | `/admin/complaints/{id}` | `support.manage` | `{"status"?, "admin_note"?}` — mavjud `support.*` ruxsatlaridan foydalanadi, yangi RBAC kodi qo'shilmagan |

### 17.3 Delivery chat — buyer↔driver ~~(Phase 14'da retired)~~

Bu yerda tavsiflangan edi (Phase 13 spec §58-59). **Phase 14'da butunlay olib
tashlandi** — `/buyer/orders/{order_id}/messages` va
`/driver/deliveries/{delivery_id}/messages` endpointlari, ular ishlatgan
`delivery_messages` jadvali bilan birga, endi mavjud emas. O'rniga umumiy
`/conversations`/`/messages` surfacesi keladi (§18.1) — xuddi shu ikki
ishtirokchi cheklovi va yakunlangandan keyin faqat-o'qish qoidasi bilan, endi
`type=BUYER_DRIVER` `Conversation` orqali (`docs/database.md` §17).

### 17.4 Admin — driver performance

| Method | Endpoint | Auth | Tavsif |
|---|---|---|---|
| GET | `/admin/drivers/{id}/performance?date_from=&date_to=` | admin (driver o'qish ruxsati) | `completed_deliveries, acceptance_rate, cancellation_rate, average_rating, average_delivery_seconds, total_distance_km, total_earnings` — bitta driverga cheklangan; platformа-keng agregat `/admin/analytics/drivers` (Phase 11) bilan aralashtirmaslik kerak |

### 17.5 Xavfsizlik

- Offer accept/reject endi minutlik rate-limitga ega (Phase 13 spec §90) —
  avval faqat lokatsiya yangilash cheklangan edi.
- Offer accept ixtiyoriy `Idempotency-Key` header qabul qiladi — qayta
  yuborilgan so'rov mavjud tayinlovga qaytadi, xatoga emas.
- Shikoyat yozuvi `against_user_id`ni client'dan hech qachon qabul
  qilmaydi — joriy/oxirgi tayinlangan haydovchi serverda aniqlanadi.
- Chat faqat ikki haqiqiy ishtirokchi o'rtasida — WebSocket kanal
  avtorizatsiyasi bilan bir xil "kim ko'ra oladi" qoidasi qayta ishlatiladi.

## 18. Communication, chat, notifications & support (Phase 14)

To'liq arxitekturaviy asoslash `docs/database.md` §17'da, biznes-qoidalar
`docs/business-logic.md` §17'da. Bu bo'lim faqat endpoint sirtini
hujjatlashtiradi.

### 18.1 Suhbatlar va xabarlar (`/conversations`, `/messages`) — umumiy chat sirt

To'rtta suhbat turi (BUYER_FARMER/BUYER_DRIVER/FARMER_DRIVER/SUPPORT) uchun
yagona sirt. §17.3'da tasvirlangan eski `/buyer/orders/{id}/messages` va
`/driver/deliveries/{id}/messages` endpointlarining o'rnini bosadi.

| Method | Endpoint | Auth | Tavsif |
|---|---|---|---|
| POST | `/conversations` | ishtirokchi bo'lishi mumkin har qanday rol | `{"type", "order_id"?, "delivery_id"?}` — get-or-create, mavjud bo'lsa qaytariladi, aks holda yaratiladi (invariant #60) |
| GET | `/conversations` | joriy foydalanuvchi | Sahifalangan `ConversationSummary` ro'yxati — har biri oxirgi xabar + `unread_count` bilan |
| GET | `/conversations/{conversation_id}` | ishtirokchi | Bitta suhbat tafsiloti |
| GET | `/conversations/{conversation_id}/messages` | ishtirokchi | Cursor pagination (50/sahifa) |
| POST | `/conversations/{conversation_id}/messages` | ishtirokchi | `{"content", "message_type"?, "reply_to_id"?, "client_message_id"?}` — idempotentlik→yozish huquqi→URL xavfsizligi→rate-limit→blok tekshiruvi tartibida (§17.1-17.3) |
| POST | `/conversations/{conversation_id}/read` | ishtirokchi | `last_read_at`ni yangilaydi — o'qilganlik holatining yagona manbasi (invariant #63) |
| POST | `/conversations/{conversation_id}/attachments` | ishtirokchi | Rasm/fayl yuklash — `ProductImageService`ning xuddi shu magic-byte tekshiruvidan foydalanadi |
| GET | `/conversations/{conversation_id}/messages/search` | ishtirokchi | `?q=` bo'yicha shu suhbat ichida qidiruv |
| PATCH | `/messages/{message_id}` | yuboruvchi (egasi) | Tahrirlash — `edited_at` belgilanadi |
| DELETE | `/messages/{message_id}` | yuboruvchi (egasi) | Soft-delete — `deleted_at` belgilanadi, qator saqlanib qoladi |
| POST | `/messages/{message_id}/report` | ishtirokchi | `{"reason", "note"?}` — admin `GET /admin/messages/reports`da ko'radi |

Realtime: presence (`user.online`/`user.offline`) va typing (`typing.start`/
`typing.stop`) mavjud `/api/v1/ws` JSON action protokoli orqali, faqat
`conversation:{id}` kanaliga obuna bo'lgan (ya'ni haqiqiy ishtirokchi)
foydalanuvchilarga tarqatiladi (§17.8).

### 18.2 Attachment'larni olish — imzolangan URL

| Method | Endpoint | Auth | Tavsif |
|---|---|---|---|
| GET | `/attachments/{attachment_id}?expires=&sig=` | **auth yo'q** (imzo o'zi ruxsat) | HMAC-SHA256 imzosi noto'g'ri/eskirgan bo'lsa `403 INVALID_ATTACHMENT_SIGNATURE` (§17.6) |

### 18.3 Bildirishnoma sozlamalari — turga xos override

| Method | Endpoint | Auth | Tavsif |
|---|---|---|---|
| GET/PUT | `/notification-preferences` | joriy foydalanuvchi | (mavjud, Phase 9) — global 5 kanal toggle |
| GET | `/notification-preferences/types` | joriy foydalanuvchi | Har bir bildirishnoma turi uchun joriy override'lar |
| PUT | `/notification-preferences/types/{notification_type}` | joriy foydalanuvchi | Kritik turni o'chirishga urinish `403 CRITICAL_NOTIFICATION_TYPE` bilan rad etiladi (invariant #64) |

### 18.4 Sessiyalar, telefon o'zgartirish, email tasdiqlash, til (`/auth/*`)

| Method | Endpoint | Auth | Tavsif |
|---|---|---|---|
| GET | `/auth/sessions` | joriy foydalanuvchi | Faol `refresh_tokens` ro'yxati (`token_hash` chiqarilmaydi) |
| DELETE | `/auth/sessions/{session_id}` | joriy foydalanuvchi (egasi) | Bitta sessiyani bekor qiladi — IDOR himoyalangan |
| POST | `/auth/phone/change-request` | joriy foydalanuvchi | Yangi raqamga OTP (`use_case=PHONE_CHANGE`) yuboradi |
| POST | `/auth/phone/change-confirm` | joriy foydalanuvchi | OTP tasdiqlansa `users.phone` yangilanadi, SECURITY_ALERT yuboriladi |
| PUT | `/auth/language` | joriy foydalanuvchi | `preferred_language` (UZ/RU/EN) |
| POST | `/auth/email/verify-request` | joriy foydalanuvchi | `email_tokens` (purpose=EMAIL_VERIFICATION) yaratadi |
| POST | `/auth/email/verify-confirm` | joriy foydalanuvchi | Token tasdiqlansa `is_email_verified=true` |

`POST /auth/verify-otp` endi qaytuvchi foydalanuvchi uchun yangi qurilmani
aniqlab (`_is_new_device()`), SECURITY_ALERT bildirishnomasini yuboradi —
yangi hisobning birinchi kirishida hech qachon yubormaydi.

### 18.5 Admin parolni tiklash — faqat `AdminUser`

Oddiy `User`larda parol yo'q (invariant #66), shuning uchun bu faqat admin
uchun.

| Method | Endpoint | Auth | Tavsif |
|---|---|---|---|
| POST | `/admin/auth/password/reset-request` | — | `{"email"}` — mavjud bo'lsa-yo'qligidan qat'iy nazar bir xil javob (enumeration himoyasi) |
| POST | `/admin/auth/password/reset-confirm` | — | `{"token", "new_password"}` |

### 18.6 Support — ticket'lar endi suhbat, ichki eslatmalar alohida

`/support/tickets/*` (foydalanuvchi tomoni, o'zgarmagan yo'llar) endi
`messages`ga yozadi, `support_ticket_messages` emas (§12.6, invariant #59).
Javob `SupportTicketDetailRead.messages: list[MessageRead]` shaklida
qaytadi, `ticket_number`/`conversation_id`/`sla_due_at`/`escalated_at`
bilan birga.

| Method | Endpoint | Auth | Tavsif |
|---|---|---|---|
| POST | `/support/tickets` | joriy foydalanuvchi | Ticket + `type=SUPPORT` `Conversation` yaratadi, SYSTEM xabar bilan `ticket_number` e'lon qilinadi |
| GET | `/support/tickets` | joriy foydalanuvchi | O'z ticket'lari |
| GET | `/support/tickets/{ticket_id}` | joriy foydalanuvchi (egasi) | Tafsilot + xabarlar |
| POST | `/support/tickets/{ticket_id}/messages` | joriy foydalanuvchi (egasi) | Umumiy `MessageService.send()`ga delegatsiya qilinadi |
| GET | `/admin/support` | `support.read` | Barcha ticket'lar, sahifalangan/filtrlangan |
| GET | `/admin/support/{ticket_id}` | `support.read` | Tafsilot |
| POST | `/admin/support/{ticket_id}/reply` | `support.manage` | Admin ishtirokchi sifatida avtomatik qo'shiladi (yoki almashtiriladi — §17.5) |
| PATCH | `/admin/support/{ticket_id}/status` | `support.manage` | RESOLVED/CLOSED — bog'liq suhbatni ham yopadi |
| PATCH | `/admin/support/{ticket_id}/priority` | `support.manage` | `sla_due_at`ni qayta boshlaydi (yig'ilmaydi) |
| PATCH | `/admin/support/{ticket_id}/assign` | `support.manage` | Ishtirokchi-almashtirish (invariant #69) |
| GET | `/admin/support/{ticket_id}/notes` | `support.read` | **Faqat admin** — foydalanuvchiga hech qachon ko'rinmaydi (invariant #67) |
| POST | `/admin/support/{ticket_id}/notes` | `support.manage` | Ichki eslatma qo'shadi |

### 18.7 Admin monitoring — suhbatlar, xabar shikoyatlari, bildirishnomalar, e'lonlar

| Method | Endpoint | Auth | Tavsif |
|---|---|---|---|
| GET | `/admin/conversations?type=` | `support.read` | Barcha suhbatlar (kuzatuv, moderatsiya uchun) |
| GET | `/admin/messages/reports` | `support.read` | Xabar bo'yicha shikoyatlar ro'yxati |
| GET | `/admin/notifications?type=` | `support.read` | Platforma-keng bildirishnoma feed'i (observability) |
| POST | `/admin/announcements` | `support.manage` | `{"title","body","target","scheduled_at"?,"expires_at"?}` — bo'sh `scheduled_at` darhol yuboradi |
| GET | `/admin/announcements` | `support.read` | Sahifalangan ro'yxat, `sent_at`/`scheduled_at` bilan |

### 18.8 Xavfsizlik

- Attachment endpoint auth talab qilmaydi — imzoning o'zi (qisqa muddatli
  HMAC) yagona ruxsat mexanizmi, chunki `<img src>` Authorization header
  yubora olmaydi (§17.6).
- Xabar yuborish anti-spam qatlamiga ega — rate-limit, uzunlik chegarasi
  (2000 belgi), URL xavfsizlik tekshiruvi (spec §66-67).
- Xabar idempotentligi — `client_message_id` + unique constraint, qayta
  yuborilgan so'rov mavjud xabarni qaytaradi, dublikat yaratmaydi.
- Ichki support eslatmalari strukturaviy jihatdan foydalanuvchiga hech
  qachon oshkor bo'lmaydi (invariant #67) — bu alohida jadval/endpoint
  to'plami, boolean flag emas.
- Email/SMS provayderlari hali ham mock (spec'ning o'zi "MVP: mock" deb
  belgilagan) — haqiqiy Twilio/SendGrid integratsiyasi qurilmagan.

## 19. Analytics, BI & Business Intelligence (Phase 15)

To'liq arxitekturaviy asoslash `docs/database.md` §18'da, biznes-qoidalar
`docs/business-logic.md` §18'da. Bu bo'lim faqat endpoint sirtini
hujjatlashtiradi.

### 19.1 Admin analytics — mavjud 8 ta (Phase 11) + yangi

Mavjud `/admin/analytics/{sales,users,drivers,farmers,products,logistics,
funnel,retention}` o'zgarishsiz qoldi (§16). Quyidagilar shu fazada
qo'shildi, barchasi `analytics.read` bilan himoyalangan (agar boshqacha
ko'rsatilmasa):

| Method | Endpoint | Auth | Tavsif |
|---|---|---|---|
| GET | `/admin/analytics/overview` | `analytics.read` | Dashboard kartochkalari — GMV/revenue/orders/completed/cancelled, har biri oldingi davr bilan solishtirilgan (spec §53-55) |
| GET | `/admin/analytics/orders` | `analytics.read` | `sales`ning alias'i — buyurtma metrikalari |
| GET | `/admin/analytics/revenue` | `analytics.financial` | Ledger-asoslangan GMV/revenue/komissiya breakdown (`ReportService.financial_report()` qayta ishlatiladi) |
| GET | `/admin/analytics/deliveries` | `analytics.read` | `logistics`ning alias'i |
| GET | `/admin/analytics/buyers` | `analytics.read` | `users`ning alias'i |
| GET | `/admin/analytics/regions` | `analytics.read` | Hudud bo'yicha orders/GMV/revenue/deliveries/farmers/drivers (spec §25-26) |
| GET | `/admin/analytics/categories` | `analytics.read` | Kategoriya/mahsulot reytingi — TOP_SELLING/MOST_VIEWED/LOW_CONVERSION/HIGH_REVENUE (spec §19) |
| GET | `/admin/analytics/leaderboard/drivers` | `analytics.read` | Haydovchi reytingi — yakunlangan yetkazishlar/daromad/baho/qabul qilish (spec §58) |
| GET | `/admin/analytics/demand-supply` | `analytics.read` | Hudud bo'yicha talab (yetkazish so'rovlari) vs taklif (mavjud haydovchilar) (spec §29-30) |
| GET | `/admin/analytics/heatmap` | `analytics.read` | Yetkazish zichligi grid (spec §27) |
| GET | `/admin/analytics/driver-supply-map` | `analytics.read` | Jonli mavjud haydovchi joylashuvlari — faqat admin/dispatch (spec §28) |
| GET | `/admin/analytics/dispatch` | `analytics.read` | O'rtacha qidiruv/taklif soni/qabul qilish/tayinlash vaqti, no-driver darajasi (spec §31-32) |
| GET | `/admin/analytics/price-distribution` | `analytics.read` | Yetkazish narxi min/o'rtacha/median/max (spec §34) |
| GET | `/admin/analytics/distance-distribution` | `analytics.read` | Masofa oraliqlari (0-5/5-10/10-20/20-30/30+ km, spec §35) |
| GET | `/admin/analytics/time-distribution` | `analytics.read` | Yetkazish vaqti oraliqlari (<30/30-60/1-2/2-4/4+ soat, spec §36) |
| GET | `/admin/analytics/peak-hours` | `analytics.read` | Soat bo'yicha buyurtmalar (Toshkent-mahalliy, spec §37) |
| GET | `/admin/analytics/peak-days` | `analytics.read` | Hafta kuni bo'yicha buyurtmalar (spec §38) |
| GET | `/admin/analytics/cohort/monthly` | `analytics.read` | Ro'yxatdan o'tgan-oy kohortasi, oy-indeksli ushlab qolish (spec §24) |
| GET | `/admin/analytics/cancellations` | `analytics.read` | Normallashtirilgan bekor qilish sababi breakdown (spec §11) |
| GET | `/admin/analytics/payment-failures` | `analytics.financial` | To'lov muvaffaqiyatsizligi sababi breakdown (spec §48) |
| GET | `/admin/analytics/metrics-dictionary` | `analytics.read` | Metrik nomi/formula/manba/egasi ro'yxati (spec §92-93) |

### 19.2 Analytics alerts (spec §61-64)

`analytics.alerts` bilan himoyalangan:

| Method | Endpoint | Auth | Tavsif |
|---|---|---|---|
| GET | `/admin/alerts/rules` | `analytics.alerts` | Alert qoidalari ro'yxati |
| POST | `/admin/alerts/rules` | `analytics.alerts` | `{"metric","operator","threshold","severity"}` |
| PATCH | `/admin/alerts/rules/{rule_id}?enabled=` | `analytics.alerts` | Qoidani yoqish/o'chirish |
| GET | `/admin/alerts` | `analytics.alerts` | Ishga tushgan alertlar tarixi, sahifalangan |
| POST | `/admin/alerts/{alert_id}/acknowledge` | `analytics.alerts` | Alertni tasdiqlash |

### 19.3 Rejalashtirilgan hisobotlar (spec §71-72)

`analytics.export` bilan himoyalangan, `/admin/reports/export` (Phase 11,
§16) bilan bir xil `ReportExport` mexanizmini ishlatadi:

| Method | Endpoint | Auth | Tavsif |
|---|---|---|---|
| POST | `/admin/scheduled-reports` | `analytics.export` | `{"report_type","format","frequency","date_from"?,"date_to"?,"deliver_email"}` |
| GET | `/admin/scheduled-reports` | `analytics.export` | O'zining rejalashtirilgan hisobotlari |
| DELETE | `/admin/scheduled-reports/{id}` | `analytics.export` | To'xtatish (`is_active=false`) |

`/admin/reports/export`ning `format`i endi `PDF`ni ham qabul qiladi;
`report_type` endi olti yangi agregat turni ham qabul qiladi:
`sales_report`/`delivery_report`/`driver_report`/`farmer_report`/
`financial_report`/`region_report` (mavjud olti raw-row turi —
`orders`/`payments`/`transactions`/`payouts`/`deliveries`/`users` —
o'zgarishsiz).

### 19.4 Rol-asoslangan self-service analytics (spec §74-76)

Har biri faqat chaqiruvchining o'z ma'lumotlarini qaytaradi (spec §88).

| Method | Endpoint | Auth | Tavsif |
|---|---|---|---|
| GET | `/driver/analytics` | DRIVER | O'z ishlash ko'rsatkichi (`DriverPerformanceRead`, Phase 13'dagi admin metodining o'zi, `driver_id` chaqiruvchidan) |
| GET | `/driver/analytics/performance` | DRIVER | Yuqoridagi bilan bir xil (aniq yo'l) |
| GET | `/driver/analytics/earnings` | DRIVER | Bugun/hafta/oy/yil/barcha vaqt daromad — ledgerdan (spec §16) |
| GET | `/driver/analytics/deliveries` | DRIVER | Ishlash ko'rsatkichining alias'i |
| GET | `/farmer/analytics` | FARMER | O'z savdo umumiy ko'rinishi (`AnalyticsService.farmer()`, `farmer_id` chaqiruvchidan) |
| GET | `/farmer/analytics/sales` | FARMER | Yuqoridagi bilan bir xil |
| GET | `/farmer/analytics/products` | FARMER | Har bir mahsulot bo'yicha ko'rishlar/buyurtmalar/sotilgan/daromad (spec §18) |
| GET | `/farmer/analytics/orders` | FARMER | Umumiy ko'rinishning alias'i |
| GET | `/buyer/analytics` | BUYER | O'z xarid statistikasi — buyurtmalar/xarajat/takroriy/sevimli kategoriyalar (spec §21) |
| GET | `/buyer/analytics/orders` | BUYER | Yuqoridagi bilan bir xil |
| GET | `/buyer/analytics/spending` | BUYER | Yuqoridagi bilan bir xil |

### 19.5 Xavfsizlik

- Analytics event yozish PII qoidasiga bo'ysunadi — `metadata`da hech
  qachon parol/OTP/to'lov ma'lumoti/chat matni saqlanmaydi (§18.1).
- Uchta yangi RBAC ruxsat kodi qo'shildi: `analytics.financial` (moliyaviy
  BI + reconciliation), `analytics.export` (BI eksport, jumladan
  rejalashtirilgan hisobotlar), `analytics.alerts` (alert qoidalarini
  boshqarish) — SUPER_ADMIN/ADMIN'ga, `analytics.financial` esa
  FINANCE_MANAGER'ga ham berilgan.
- Self-service endpointlar (`/driver/analytics`, `/farmer/analytics`,
  `/buyer/analytics`) hech qachon chaqiruvchidan boshqa `driver_id`/
  `farmer_id`/`buyer_id` qabul qilmaydi — har doim autentifikatsiya
  dependency'sidan (`get_current_driver_profile`/
  `get_current_farmer_profile`/`require_buyer`) olinadi.
- Katta eksport (CSV/XLSX) generator orqali sahifalab yoziladi — 100,000+
  qatorli so'rov API'ni bloklamaydi va xotira ishlatilishini oshirmaydi
  (§18.6).

## 20. Smart Dispatch & Dynamic Pricing Engine (Phase 16)

To'liq arxitekturaviy asoslash `docs/database.md` §19'da, biznes-qoidalar
`docs/business-logic.md` §19'da. Mavjud `/driver/offers/*`,
`/driver/deliveries/*`, `/driver/location`, `/admin/deliveries/*` (Phase
8/11/13) o'zgarishsiz qoladi — bu bo'lim faqat shu fazada qo'shilgan
endpoint sirtini hujjatlashtiradi.

### 20.1 Buyer — narx breakdown

| Method | Endpoint | Auth | Tavsif |
|---|---|---|---|
| GET | `/buyer/orders/{order_id}/price-breakdown` | BUYER (egasi) | Yetkazish narxining to'liq tarkibi — base/distance/weight/vehicle/urgency/time/demand/discount/total, `pricing_version` (spec §95) |

### 20.2 Driver — proof-of-delivery

| Method | Endpoint | Auth | Tavsif |
|---|---|---|---|
| POST | `/driver/deliveries/{delivery_id}/proof` | DRIVER (tayinlangan) | Ixtiyoriy foto yoki imzo yuklash (`kind=photo\|signature`, multipart) — spec §75 |

### 20.3 Admin — jonli dispatch boshqaruvi (`dispatch.manage`)

`/admin/deliveries/*` (monitoring + reassign, Phase 8/11) bilan bir
qatorda, alohida `dispatch.manage` ruxsati bilan himoyalangan:

| Method | Endpoint | Tavsif |
|---|---|---|
| GET | `/admin/dispatch/overview` | Jonli holat — searching/offer_sent/assigned/in_transit/failed soni, mavjud/band haydovchilar |
| GET | `/admin/dispatch/{delivery_request_id}/logs` | Bitta yetkazish uchun dispatch audit jurnali (`dispatch_logs`, spec §61-63) |
| POST | `/admin/dispatch/{delivery_request_id}/retry` | Yangi dispatch turini majburlash (SEARCHING/OFFER_SENT/FAILED holatlaridan) |
| POST | `/admin/dispatch/{delivery_request_id}/cancel` | Dispatch quvuridagi yetkazishni majburan bekor qilish — FAILED holatiga o'tkazadi, buyer keyingi qadamni tanlaydi (spec §108-109) |

### 20.4 Admin — narxlash boshqaruvi (`pricing.manage`)

| Method | Endpoint | Tavsif |
|---|---|---|
| GET / POST | `/admin/pricing/rules` | `PricingRule` ro'yxati / yaratish |
| PATCH / DELETE | `/admin/pricing/rules/{rule_id}` | `PricingRule` yangilash / o'chirish |
| GET / POST | `/admin/pricing/surge-rules` | `SurgeRule` ro'yxati / yaratish |
| PATCH / DELETE | `/admin/pricing/surge-rules/{rule_id}` | `SurgeRule` yangilash / o'chirish |
| POST | `/admin/pricing/simulate` | Narx simulyatori — haqiqiy `DeliveryFeeService` bilan hisoblaydi, natija checkout'dagi bilan hech qachon farqlanmaydi (spec §99-101) |
| POST | `/admin/pricing/simulate-dispatch` | Dispatch simulyatori — haqiqiy nuqta uchun kim va qanday ball bilan tanlangan bo'lardi, offer yaratmasdan (spec §99-102) |

### 20.5 Feature flags

`SMART_DISPATCH`/`DYNAMIC_PRICING`/`PARALLEL_OFFERS`/`SURGE_PRICING` —
mavjud generic `GET/PATCH /admin/settings/flags` (Phase 11) orqali
boshqariladi, alohida endpoint qo'shilmadi.

### 20.6 Xavfsizlik

- `dispatch.manage` va `pricing.manage` — ikkita yangi RBAC ruxsat kodi,
  SUPER_ADMIN/ADMIN avtomatik, LOGISTICS_MANAGER'ga aniq berilgan.
- `/driver/deliveries/{id}/proof` faqat shu yetkazishga tayinlangan
  haydovchiga ruxsat beradi (`_get_owned_active_assignment`, mavjud
  IDOR-himoyasi naqshi) va rasm validatsiyasi mahsulot rasmlari bilan
  bir xil magic-byte tekshiruvidan o'tadi.
- `/admin/pricing/simulate` haqiqiy `DeliveryFeeService`ni chaqiradi —
  admin panel va checkout hech qachon har xil formula ishlatmaydi
  (kritik talab, spec §101).

## 21. Marketplace, Product Discovery & B2B Ordering Engine (Phase 17)

To'liq arxitekturaviy asoslash `docs/database.md` §20'da, biznes-qoidalar
`docs/business-logic.md` §20'da. Mavjud `/products`, `/marketplace/*`,
`/categories`, `/cart`, `/checkout`, `/buyer/orders`, `/farmer/products`
(Phase 6/7/12) o'zgarishsiz qoladi — bu bo'lim faqat shu fazada
qo'shilgan endpoint sirtini hujjatlashtiradi.

### 21.1 Kategoriya — daraxt va tafsilot

| Method | Endpoint | Tavsif |
|---|---|---|
| GET | `/categories/tree` | Faol kategoriyalar ota-bola daraxt shaklida (spec §16) |
| GET | `/categories/{id}` | Bitta kategoriya tafsiloti (spec §17) |
| GET | `/marketplace/categories` | Endi keshlangan (§138) |

### 21.2 Mahsulot — yangi filtr, saralash, "mashhur", hisobot

| Method | Endpoint | Auth | Tavsif |
|---|---|---|---|
| GET | `/products/popular` | — | Marketplace bo'ylab mashhur mahsulotlar, keshlangan (spec §71, §138) |
| POST | `/products/{id}/report` | BUYER | Mahsulotni shikoyat qilish — FAKE_PRODUCT/WRONG_PRICE/WRONG_DESCRIPTION/LOW_QUALITY/FRAUD/OTHER (spec §32) |

`GET /products`/`/marketplace/products`/`/marketplace/search` endi
`quality_grade` va `harvest_within_days` (freshness) filtrlarini,
`sort=best_match` qiymatini qabul qiladi; qidiruv (`q`) endi kirill/lotin
ikkala yozuvda ham ishlaydi (spec §21). Mahsulot javoblarida endi
`sku`, `quality_grade`, `origin_region`, `expiry_date`, `price_tiers`,
`stock_display` (IN_STOCK/LOW_STOCK/OUT_OF_STOCK — aniq son emas) maydonlari bor.

### 21.3 Fermer — narx/zaxira tarixi, ko'p rasm, bulk import

| Method | Endpoint | Tavsif |
|---|---|---|
| GET | `/farmer/products/{id}/price-history` | Narx o'zgarishi tarixi (spec §108) |
| GET | `/farmer/products/{id}/inventory-history` | Zaxira o'zgarishi jurnali — SALE/RESERVATION/RELEASE/ADJUSTMENT/RESTOCK (spec §109-110) |
| PATCH | `/farmer/products/{id}/images/{image_id}/primary` | Asosiy rasmni belgilash (spec §13) |
| POST | `/farmer/products/bulk-import` | CSV orqali ko'plab mahsulot yaratish — fonda ishlaydi (spec §62-64) |
| GET | `/farmer/products/bulk-import` | Mening import ishlarim ro'yxati |
| GET | `/farmer/products/bulk-import/{job_id}` | Import ishi holati + xato hisoboti |

### 21.4 B2B muzokara — RFQ / Quote (spec §83-88)

| Method | Endpoint | Auth | Tavsif |
|---|---|---|---|
| POST | `/rfqs` | BUYER | Narx so'rovi yaratish |
| GET | `/rfqs` | BUYER | Mening so'rovlarim |
| GET | `/rfqs/{id}` | BUYER | So'rov tafsiloti |
| POST | `/rfqs/{id}/cancel` | BUYER | So'rovni bekor qilish |
| GET | `/rfqs/{id}/quotes` | BUYER | So'rovga kelgan takliflar |
| POST | `/quotes/{id}/accept` | BUYER | Taklifni qabul qilish — **buyurtma yaratadi** (invoice bilan) |
| POST | `/quotes/{id}/reject` | BUYER | Taklifni rad etish |
| GET | `/farmer/rfqs` | FARMER | O'z mahsulotlariga kelgan ochiq so'rovlar |
| POST | `/farmer/rfqs/{id}/quotes` | FARMER | Taklif yuborish |

### 21.5 Recurring order (spec §89-91, arxitektura)

| Method | Endpoint | Auth | Tavsif |
|---|---|---|---|
| POST | `/recurring-orders` | BUYER | Doimiy buyurtma yaratish (WEEKLY/MONTHLY) |
| GET | `/recurring-orders` | BUYER | Ro'yxat |
| GET | `/recurring-orders/{id}` | BUYER | Tafsilot |
| PATCH | `/recurring-orders/{id}` | BUYER | To'xtatish/davom ettirish/bekor qilish/miqdor o'zgartirish |

### 21.6 Invoice (spec §100-103)

| Method | Endpoint | Auth | Tavsif |
|---|---|---|---|
| GET | `/orders/{id}/invoice` | Buyer yoki Farmer (order egalari) | Invoice ma'lumotlari (JSON) |
| GET | `/orders/{id}/invoice/pdf` | Buyer yoki Farmer | Invoice PDF fayli |

### 21.7 Admin

| Method | Endpoint | Ruxsat | Tavsif |
|---|---|---|---|
| GET | `/admin/products/reports` | `products.read` | Barcha mahsulot shikoyatlari ro'yxati |

### 21.8 Xavfsizlik

- `/products/{id}/report` — faqat autentifikatsiyalangan BUYER, mahsulot
  hali buyurtma qilinmagan bo'lsa ham ishlaydi (order_id talab
  qilinmaydi, spec §32ning o'zi shunday).
- `/farmer/rfqs/{id}/quotes` — faqat shu mahsulotning egasi fermer
  taklif yubora oladi (`product.farmer_id != farmer.id` → 403 Forbidden,
  IDOR himoyasi, `tests/test_phase17_marketplace_db.py` bilan
  tasdiqlangan).
- `/orders/{id}/invoice` — `InvoiceService.get_for_user` buyer yoki
  farmer egaligini tekshiradi, boshqa hech kim ko'ra olmaydi.
- `/farmer/products/bulk-import` — yuklangan CSV hajmi
  `BULK_IMPORT_MAX_ROWS` (default 5000) dan oshsa rad etiladi; har bir
  qator xuddi bitta qo'lda yaratish kabi `FarmerSuspendedError`/
  moderatsiya qoidalariga bo'ysunadi.
- Narx — checkout va RFQ-qabul ikkalasi ham `calculate_unit_price()`ni
  backend'da chaqiradi, frontend yuborgan hech qanday narxga ishonilmaydi
  (kritik talab, spec §144).

## 22. Payment, Wallet, Escrow & Financial System (Phase 18)

To'liq arxitekturaviy asoslash `docs/database.md` §21'da, biznes-qoidalar
`docs/business-logic.md` §21'da. Mavjud `/farmer/payouts`,
`/driver/payouts`, `/farmer/wallet`, `/driver/wallet`, `/buyer/orders/
{id}/refund-request`, `/buyer/refunds`, `/admin/refunds`, `/admin/payouts`,
`/admin/finance/*` (Phase 10) o'zgarishsiz qoladi — bu bo'lim faqat shu
fazada qo'shilgan endpoint sirtini hujjatlashtiradi.

### 22.1 Dispute — buyer nizo ochish va admin ko'rib chiqish (spec §57-61)

| Method | Endpoint | Auth | Tavsif |
|---|---|---|---|
| POST | `/buyer/orders/{order_id}/disputes` | BUYER | To'langan buyurtma bo'yicha nizo ochish — escrow'ni muzlatadi |
| GET | `/buyer/disputes` | BUYER | Mening nizolarim ro'yxati |
| GET | `/buyer/disputes/{id}` | BUYER | Nizo tafsiloti |
| GET | `/admin/disputes` | `disputes.manage` | Barcha nizolar ro'yxati (status filtri bilan) |
| POST | `/admin/disputes/{id}/resolve` | `disputes.manage` | Hal qilish — FULL_REFUND/PARTIAL_REFUND/RELEASE_FUNDS/REJECT |

### 22.2 Withdrawal — spec'ning so'zma-so'z yo'l nomi, mavjud Payout ustidan wrapper

| Method | Endpoint | Auth | Tavsif |
|---|---|---|---|
| POST | `/withdrawals` | FARMER yoki DRIVER | Pul yechish so'rovi — chaqiruvchining profiliga qarab avtomatik yo'naltiriladi |
| GET | `/withdrawals` | FARMER yoki DRIVER | Mening pul yechish tarixim |
| GET | `/withdrawals/{id}` | FARMER yoki DRIVER | Bitta so'rov tafsiloti |
| POST | `/admin/payouts/{id}/retry` | `payouts.manage` | FAILED payout'ni qayta urinish (`payout_max_retries`gacha) |

### 22.3 Buyer wallet (spec §22 — WalletOwnerType kengaytmasi)

| Method | Endpoint | Auth | Tavsif |
|---|---|---|---|
| GET | `/buyer/wallet` | BUYER | Balans (bugun har doim 0 — hech narsa hali kredit qilmaydi, kelajakdagi store-credit uchun infratuzilma) |

### 22.4 Admin finance dashboard kengaytmasi

`GET /admin/finance/dashboard` javobiga uchta yangi maydon qo'shildi:
`pending_escrow` (hozir HELD+RELEASE_PENDING+DISPUTED holatidagi escrow
summasi — sana oralig'iga bog'liq emas), `commission_total` (yalpi,
refunddan oldingi), `net_revenue` (hozircha mavjud `platform_revenue`
bilan bir xil — boshqa platforma xarajati modellashtirilmagan).

### 22.5 Xavfsizlik

- `/buyer/orders/{order_id}/disputes` — faqat buyurtma egasi buyer,
  bitta buyurtmaga faqat bitta OCHIQ nizo (`DISPUTE_ALREADY_OPEN`, 409).
- `/buyer/disputes/{id}` — `DisputeService.get_owned()` faqat
  `opened_by_user_id == chaqiruvchi` bo'lsa qaytaradi, aks holda 404
  (IDOR himoyasi, mavjudlikni oshkor qilmaydi).
- `/admin/disputes/{id}/resolve` — refund provider darajasida
  muvaffaqiyatsiz bo'lsa, `DISPUTE_REFUND_FAILED` (502) qaytariladi va
  nizo OPEN holatida qoladi — soxta "hal qilindi" holati yo'q.
- `/withdrawals` — `_resolve_owner()` chaqiruvchining `farmer_profile`/
  `driver_profile`sini tekshiradi; ikkalasi ham yo'q bo'lsa 403
  Forbidden (masalan, faqat buyer bo'lgan foydalanuvchi).
- Komissiya stavkasi — har doim `Payment.commission_rate_snapshot`dan
  o'qiladi, joriy sozlama yoki qoidadan emas (invariant #100,
  `docs/business-logic.md` §21).

## 23. Admin Panel, Analytics, AI & Platform Intelligence (Phase 19)

To'liq arxitekturaviy asoslash `docs/database.md` §22'da, biznes-qoidalar
`docs/business-logic.md` §22'da. Mavjud `/admin/analytics/*`,
`/admin/users`, `/admin/farmers`, `/admin/drivers`, `/admin/orders`,
`/admin/deliveries`, `/admin/finance/*` (Phase 11/15) o'zgarishsiz
qoladi — bu bo'lim faqat shu fazada qo'shilgan endpoint sirtini
hujjatlashtiradi.

### 23.1 Fraud/risk scoring (spec §67, §117)

| Method | Endpoint | Ruxsat | Tavsif |
|---|---|---|---|
| GET | `/admin/risk/users` | `risk.read` | Foydalanuvchi risk skorlari (level/min_score filtri bilan) |
| GET | `/admin/risk/orders` | `risk.read` | Buyurtma risk skorlari |
| POST | `/admin/risk/users/{user_id}/recompute` | `risk.manage` | Skorni hozir qayta hisoblash |
| POST | `/admin/risk/orders/{order_id}/recompute` | `risk.manage` | Skorni hozir qayta hisoblash |

### 23.2 AI (spec §118) — barchasi qoidaga asoslangan fallback ustida

| Method | Endpoint | Auth | Tavsif |
|---|---|---|---|
| POST | `/ai/recommendations` | BUYER | Mahsulot + fermer tavsiyalari |
| POST | `/ai/forecast` | `ai.read` | GMV/orders forecast (moving average) |
| POST | `/ai/price-recommendation` | FARMER | Mening mahsulotim uchun narx tavsiyasi |
| POST | `/ai/admin-query` | `ai.read` | Admin yordamchisiga savol berish (read-only) |

### 23.3 Admin escrow + commission-rule (Phase 18'ning yopilgan bo'shlig'i)

| Method | Endpoint | Ruxsat | Tavsif |
|---|---|---|---|
| GET | `/admin/escrows` | `escrows.read` | Barcha escrow'lar |
| GET | `/admin/escrows/{id}` | `escrows.read` | Escrow tafsiloti |
| POST | `/admin/escrows/{id}/release` | `disputes.manage` | Qo'lda hozir chiqarish |
| GET | `/admin/commission-rules` | `commission_rules.manage` | Ro'yxat |
| POST | `/admin/commission-rules` | `commission_rules.manage` | Yaratish |
| PATCH | `/admin/commission-rules/{id}` | `commission_rules.manage` | Yangilash |
| DELETE | `/admin/commission-rules/{id}` | `commission_rules.manage` | O'chirish |

### 23.4 Admin MFA (spec §108-109)

| Method | Endpoint | Tavsif |
|---|---|---|
| POST | `/admin/auth/mfa/enroll` | TOTP sirini boshlash — QR uchun `otpauth_uri` qaytaradi |
| POST | `/admin/auth/mfa/confirm` | Kodni tasdiqlash — MFA yoqiladi |
| POST | `/admin/auth/mfa/disable` | MFA'ni o'chirish |
| POST | `/admin/auth/login` | Endi ixtiyoriy `mfa_code` maydonini qabul qiladi |

### 23.5 GDPR data requests (spec §106-107)

| Method | Endpoint | Auth | Tavsif |
|---|---|---|---|
| POST | `/users/me/data-export` | Har qanday rol | Ma'lumotlarim eksporti (sinxron) |
| POST | `/users/me/data-deletion` | Har qanday rol | Hisobni o'chirish so'rovi (admin ko'rib chiqadi) |
| GET | `/users/me/data-requests` | Har qanday rol | Mening so'rovlarim |
| GET | `/admin/data-requests` | `data_requests.manage` | Barcha so'rovlar |
| POST | `/admin/data-requests/{id}/process` | `data_requests.manage` | Tasdiqlash/rad etish |

### 23.6 A/B testing (spec §102-103, arxitektura)

| Method | Endpoint | Ruxsat | Tavsif |
|---|---|---|---|
| GET | `/admin/experiments` | `experiments.manage` (faqat SUPER_ADMIN) | Ro'yxat |
| POST | `/admin/experiments` | `experiments.manage` | Yaratish (kalit + variantlar) |
| GET | `/admin/experiments/{id}/conversion` | `experiments.manage` | Variant bo'yicha conversion hisoboti |

### 23.7 Buyer verification + document review + analytics kengaytmasi

| Method | Endpoint | Ruxsat | Tavsif |
|---|---|---|---|
| PATCH | `/admin/buyers/{id}/verification` | `buyers.verify` | Business verifikatsiya |
| POST | `/admin/farmers/documents/{id}/approve` | `farmers.verify` | Hujjatni tasdiqlash |
| POST | `/admin/farmers/documents/{id}/reject` | `farmers.verify` | Hujjatni rad etish |
| GET | `/admin/analytics/active-users` | `analytics.read` | DAU/WAU/MAU |
| GET | `/admin/analytics/product-funnel` | `analytics.read` | VIEW→CART→ORDER→PAYMENT→COMPLETED |
| GET | `/admin/analytics/abandoned-carts` | `analytics.read` | Checkout qilinmagan savatlar |
| GET | `/admin/analytics/abandoned-checkouts` | `analytics.read` | To'lanmagan buyurtmalar |
| GET | `/admin/analytics/zero-result-searches` | `analytics.read` | Natija bermagan qidiruvlar |

### 23.8 Xavfsizlik

- `/ai/*` — barcha endpointlar `ai_rate_limit_per_minute` (10/daqiqa)
  bilan cheklangan (spec §98); `/ai/admin-query` faqat `ai.read`
  permission'iga ega admin uchun va hech qachon yozish amalini bajarmaydi
  (spec §95).
- `/admin/risk/*` — `risk.read` (ko'rish) va `risk.manage` (qayta
  hisoblash/cheklash) alohida permission'lar bilan ajratilgan.
- `/admin/experiments` — faqat SUPER_ADMIN (`experiments.manage`
  `settings.manage`/`feature_flags.manage`/`admin_users.manage` bilan bir
  qatorda faqat SUPER_ADMIN'ga berilgan, spec §36).
- `/admin/auth/mfa/*` — faqat haqiqiy `AdminUser` yozuviga ega
  (legacy `User(role=ADMIN)` login yo'li uchun mavjud emas,
  `MFA_NOT_ENABLED`/authError qaytaradi).
- `/users/me/data-deletion` — hech qachon darhol o'chirmaydi, faqat
  so'rov yaratadi; admin tasdiqlagandan keyin ham faqat deaktivatsiya
  qiladi, moliyaviy yozuvlarni saqlab qoladi.
