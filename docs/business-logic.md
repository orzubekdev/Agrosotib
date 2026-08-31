# Agrosotib — Business Logic

## 1. Order lifecycle ✅ (Phase 7)

```
PENDING → CONFIRMED → FARMER_ACCEPTED → PREPARING → READY_FOR_PICKUP → (delivery method bo'yicha branch) → ... → COMPLETED
                                                                                                            → CANCELLED (faqat PENDING/CONFIRMED/FARMER_ACCEPTEDdan)
```

Har bir status o'zgarishi `order_status_history`ga yoziladi (`docs/database.md` §3) va
`OrderStatusService.transition()` (`backend/app/services/order_status_service.py`) orqali
o'tadi — bu yagona joy `Order.status`ni o'zgartirishga ruxsat berilgan. Noto'g'ri
ketma-ketlikdagi o'tish `400 INVALID_ORDER_TRANSITION` bilan rad etiladi (masalan
`PICKED_UP`dan keyin `CANCELLED`ga o'tish taqiqlanadi — faqat uchta dastlabki bosqichdan
bekor qilish mumkin, §11).

## 2. Delivery method tanlash

Checkout paytida buyer 3 usuldan birini tanlaydi:

| Usul | Oqim |
|---|---|
| **PICKUP** | Buyer fermer manziliga o'zi boradi. Driver matching kerak emas. |
| **FARMER_DELIVERY** | Fermer o'zi yetkazadi. Driver matching kerak emas, lekin order statusida `DELIVERED` bosqichi bor. |
| **AGROSOTIB_DRIVER** | Driver matching algoritmi ishga tushadi (§3). |

## 3. Driver matching algoritmi ✅ (Phase 8)

Farmer `POST /farmer/orders/{id}/ready` chaqirganda (`AGROSOTIB_DRIVER` uchun),
`DriverMatchingService.find_and_offer()` ishga tushadi:

1. Pickup manzili order'ning `pickup_address`idan olinadi (checkoutda allaqachon aniqlangan,
   `docs/business-logic.md` §10)
2. `DRIVER_SEARCH_RADII` (5/10/20/30 km) bo'yicha kengaytiruvchi qidiruv — har radiusda birinchi
   marta mos nomzodlar topilsa, kengaytirish to'xtaydi (`DriverProfileRepository.find_eligible_nearby`,
   `ST_DWithin` + join orqali bitta so'rovda)
3. Har bir nomzod uchun eligibility (spec §15): `user.is_active`,
   `verification_status == APPROVED`, `status == AVAILABLE`, kamida bitta faol va yetarli
   sig'imli (`capacity_kg >= cargo_weight_kg`) transport, transport hujjatlari muddati o'tmagan
   (`VehicleRepository.has_expired_document`), joylashuvi ma'lum
4. Topilgan nomzodlar **matching score** bo'yicha saralanadi (past ball — yaxshi):

```
score = distance_score      * 0.45
      + rating_score        * 0.20
      + acceptance_score    * 0.15
      + vehicle_match_score * 0.10
      + idle_time_score     * 0.10
```

- `distance_score` — masofa / qidiruv radiusi (0-1, yaqinroq past)
- `rating_score` — `(5 - driver.rating) / 5` (yuqori reyting past ball)
- `acceptance_score` — `(100 - acceptance_rate) / 100` (§53 pastda)
- `vehicle_match_score` — `vehicle_type_required` berilgan bo'lsa 0 (aniq mos kelgan), aks holda
  transport sig'imining yuk og'irligidan qancha ortiqligiga qarab (ortiqcha katta — yuqoriroq ball)
- `idle_time_score` — oxirgi joylashuv yangilanganidan necha daqiqa o'tgani (yangi — past ball,
  60+ daqiqa yoki umuman yo'q — maksimal ball)

Og'irliklar `DRIVER_RANKING_WEIGHT_*` env orqali sozlanadi (§17-18).

5. Eng yaxshi `DRIVER_OFFERS_BATCH_SIZE` (3-5) taga bir vaqtda taklif (`driver_offers`, `status=SENT`)
   yuboriladi — har biriga `NEW_DRIVER_JOB` notification + `/ws/driver` orqali `NEW_OFFER` event
6. Driver **ACCEPT** qilsa (`POST /driver/offers/{id}/accept`) → `delivery_requests.status =
   ASSIGNED`, `driver_assignments` yaratiladi, qolgan `SENT` takliflar `CANCELLED` qilinadi
   (`OFFER_CANCELLED` eventi bilan), `driver.status = BUSY`, order `DRIVER_ASSIGNED`ga o'tadi
7. Driver **REJECT** qilsa (`{"reason": ...}`) yoki 30 soniyada javob bermasa (`offer_expiration_job`)
   → batch bo'shab qolganda darhol yangi qidiruv (`_maybe_retry_search`) boshlanadi
8. Hech kim topilmasa: `delivery_requests.status` `SEARCHING`da qoladi, `search_attempts` oshadi,
   `driver_search_retry_job` keyinroq qayta urinadi (spec §49-50)

Reject sabablari: `LOW_PRICE`, `TOO_FAR`, `HEAVY_CARGO`, `BUSY`, `WRONG_ROUTE`, `OTHER`

## 4. Driver acceptance statistikasi ✅ (Phase 8)

`driver_profiles.acceptance_rate` har bir accept/reject'dan keyin sinxron qayta hisoblanadi
(`DriverOfferService._recompute_acceptance_rate`, spec §53):

```
acceptance_rate = accepted_offers / (accepted_offers + rejected_offers + expired_offers) * 100
```

`CANCELLED` takliflar (boshqa driver g'olib chiqqani uchun) hisobga kirmaydi — driverning o'z
qarori emas. `EXPIRED` esa `REJECTED` bilan bir xil tarzda hisoblanadi (`offer_expiration_job`
tegishli driverlar uchun ham qayta hisoblaydi).

**MVP'da avtomatik penalty/dynamic pricing yo'q** — `acceptance_rate` faqat ranking score'ning
(`acceptance_score`, §3) bir qismi sifatida ishlatiladi. Kelajakda ko'p reject qilingan
yo'nalish/vaqt uchun narxni avtomatik oshirish mumkin bo'lgan arxitektura
(`DeliveryPricingService`, §5 pastda) allaqachon alohida servis sifatida ajratilgan.

## 5. Delivery price formula ✅ (Phase 7 checkout, Phase 8 driver payout)

```
delivery_price = base_price
                + distance_km * price_per_km
                + weight_kg   * price_per_kg
                + vehicle_fee
                + urgency_fee
```

**Misol:**
```
base_price   = 30 000 UZS
distance     = 200 km  × 2 500 UZS/km   = 500 000
weight       = 1 000 kg × 100 UZS/kg    = 100 000
vehicle_fee                             = 100 000
urgency_fee                             = 30 000
----------------------------------------------------
TOTAL                                   = 760 000 UZS
```

Barcha koeffitsientlar (`base_price`, `price_per_km`, `price_per_kg`, `vehicle_fee`,
`urgency_fee`) `Settings` (`DELIVERY_*` env o'zgaruvchilari) orqali sozlanadi, hardcode
qilinmagan. Bitta joyda amalga oshirilgan — `DeliveryFeeService`
(`backend/app/services/delivery_fee_service.py`, Phase 7), checkout paytida buyerga
ko'rsatiladigan yetkazib berish narxini hisoblaydi. `DeliveryPricingService` (Phase 8,
`delivery_pricing_service.py`) shu servisning nomlangan aliasi — driverga taklif qilinadigan
`offered_price` xuddi shu `total_price`, alohida ikkinchi formula yo'q (ikkalasi orasida drift
bo'lmasligi uchun ataylab).

## 6. Komissiya

Admin komissiya foizini sozlaydi (default **7%**).

```
commission = product_total * commission_rate
farmer_payout = product_total - commission
```

**Misol:**
```
Product total = 1 000 000 UZS
Commission (7%) = 70 000 UZS
Farmer payout = 930 000 UZS
```

Delivery narxi (agar `AGROSOTIB_DRIVER` tanlangan bo'lsa) alohida hisoblanadi va to'liq driverga
to'lanadi — MVP'da driver-tomon platforma komissiyasi olinmaydi (§37, keyingi bosqich). Ledgerga
`DRIVER_PAYOUT` tranzaksiyasi `DeliveryService.complete()` ichida, `delivery_code` to'g'ri
tasdiqlanib order `COMPLETED` bo'lgandan so'ng yoziladi — buyer to'lovi va `PLATFORM_COMMISSION`
esa `PaymentService`da to'lov muvaffaqiyatli bo'lganda (bu ikkisi turli vaqtda sodir bo'ladi,
`docs/business-logic.md` §10ga qarang).

Barcha pul harakatlari `transactions` jadvaliga ledger sifatida yoziladi: `BUYER_PAYMENT`,
`PLATFORM_COMMISSION`, `FARMER_PAYOUT`, `DRIVER_PAYOUT`, `REFUND`. Har biri tegishli DB
transaction ichida, hech qachon alohida/kechiktirilgan holda emas (§16 pastda).

## 7. Driver status va job assignment qoidalari ✅ (Phase 8)

- `OFFLINE` → yangi ish kelmaydi, location update rad etiladi (`LOCATION_NOT_ALLOWED`)
- `AVAILABLE` → matching algoritmiga ko'rinadi (`verification_status == APPROVED` sharti bilan)
- `BUSY` / `ON_DELIVERY` → yangi taklif yuborilmaydi (`DriverProfileRepository.find_eligible_nearby`
  faqat `AVAILABLE`ni tanlaydi); shu holatlardan `OFFLINE`ga to'g'ridan-to'g'ri o'tish rad etiladi
  (`DRIVER_HAS_ACTIVE_DELIVERY`) — avval yetkazishni yakunlash yoki bekor qilish kerak
- **Bitta delivery request bir vaqtning o'zida faqat bitta active driverga biriktiriladi** — accept
  paytida `DeliveryRequestRepository.lock()` (`SELECT ... FOR UPDATE`) qatorni qulflaydi, so'ng
  statusi qayta tekshiriladi; allaqachon `ASSIGNED` bo'lsa `409 DELIVERY_ALREADY_ASSIGNED`
  (`DriverOfferService.accept`, Phase 8 spec §23)
- Driver bekor qilsa (`POST /driver/deliveries/{id}/cancel`, faqat `ASSIGNED`/`DRIVER_ARRIVED`dan)
  — `driver_assignments`dagi joriy qator yopiladi (`cancelled_at`), delivery `SEARCHING`ga qaytadi
  va darhol qayta matching boshlanadi; yangi driver qabul qilsa **yangi** `driver_assignments`
  qatori yaratiladi (bir nechta qator — bitta delivery request uchun, §26/§51)

## 8. Muhim biznes qoidalar (invariantlar)

1. Farmer tasdiqlanmasdan (`farmer_profiles.verification_status == APPROVED`) mahsulot sotolmaydi — `require_approved_farmer()` dependency shuni bajaradi (Phase 4, ishlatilishi Phase 5+)
2. Driver tasdiqlanmasdan (`driver_profiles.verification_status == APPROVED`, hujjatlar `APPROVED`) delivery qabul qila olmaydi
3. Driver faqat vehicle capacity ichidagi yukni qabul qiladi
4. Faqat `AVAILABLE` driverga yangi joblar yuboriladi
5. Bitta delivery — bitta active driver
6. Order status faqat belgilangan ketma-ketlikda o'zgaradi (state machine, §1)
7. `CANCELLED` order qayta active bo'la olmaydi
8. Komissiya tranzaksiyasi har doim order to'lovi bilan birga yoziladi
9. `SUSPENDED` farmer (admin tomonidan, `farmer_profiles.status`) yangi buyurtma qabul qila olmaydi va mahsulotini ACTIVE qila olmaydi — `verification_status == APPROVED` bo'lsa ham (`require_approved_farmer()` ikkalasini ham tekshiradi, Phase 4 §17)
10. `SUSPENDED` buyer (admin tomonidan, `buyer_profiles.status`) yangi buyurtma bera olmaydi va favoritelarini o'zgartira olmaydi, lekin login qilish va o'z profili/manzillarini ko'rish/tahrirlash imkoniyatini saqlab qoladi — `require_active_buyer()` ikkinchisini bloklamaydi (Phase 5 §19)
11. Buyer o'zining favorite (farmer/product) yozuvini faqat bir marta yarata oladi — takroriy so'rov idempotent (xato emas, mavjud yozuv qaytariladi); `favorites` jadvalidagi partial unique indexlar buni DB darajasida ham kafolatlaydi (Phase 5 §16)
12. APPROVED+ACTIVE bo'lmagan fermerning mahsuloti `ACTIVE` bo'la olmaydi — so'ralgan status shunday bo'lsa ham, service uni majburan `DRAFT`ga tushiradi; `SUSPENDED` fermer yangi mahsulot yarata olmaydi (Phase 6 §9)
13. Mahsulot `available_quantity`si `0`ga tushsa `ACTIVE` avtomatik `OUT_OF_STOCK`ga o'tadi va aksincha qayta to'ldirilsa `ACTIVE`ga qaytadi — bu faqat `ACTIVE`↔`OUT_OF_STOCK` juftligiga tegishli, `DRAFT`/`INACTIVE` qo'lda boshqariladigan holatlar bo'lgani uchun miqdor o'zgarishidan ta'sirlanmaydi (Phase 6 §9)
14. Mahsulotni o'chirish — agar unga bog'liq `order_items` bo'lmasa hard delete, bo'lsa `INACTIVE`ga o'tkaziladi (soft delete), chunki o'tgan buyurtmalarning tarixi yo'qolmasligi kerak (Phase 6 §11, `docs/database.md` §4)
15. Savatga mahsulot qo'shilganda narx (`price_snapshot`) o'sha paytdagi narx bilan qotiriladi; agar keyin fermer narxni o'zgartirsa, savat elementi `price_changed=true` bilan belgilanadi va checkout-oldi tekshiruv (`GET /buyer/cart/validate`) buni xato sifatida qaytaradi — buyer avval savatni yangilashi kerak (Phase 6 §21, §28)
16. Checkout muvaffaqiyatsiz bo'lsa (istalgan validatsiya xatosi) hech narsa yaratilmaydi — order, order_item, stock decrement, cart clear — bittasi ham; bitta DB transaction ichida faqat oxirida bitta `commit()` (Phase 7 §12)
17. Bir vaqtning o'zida ikki buyer bitta mahsulotni sotib olishga urinsa, faqat bittasi to'liq muvaffaqiyatli bo'ladi — mahsulotlar checkout boshida ID bo'yicha saralangan tartibda `SELECT ... FOR UPDATE` bilan qulflanadi (Phase 7 §7, deadlock oldini olish uchun tartib muhim)
18. Order statusini faqat `OrderStatusService.transition()` o'zgartira oladi — hech qanday route/service `order.status = ...` to'g'ridan-to'g'ri yozmaydi; ruxsatsiz o'tish `INVALID_ORDER_TRANSITION` (Phase 7 §44)
19. Buyer bekor qilishi faqat `PENDING`/`CONFIRMED`/`FARMER_ACCEPTED`dan ishlaydi; farmer rad etishi faqat `PENDING`dan — ikkalasi ham bekor qilingan order uchun kamaytirilgan stockni qaytaradi (Phase 7 §18/§22)
20. To'lov summasi har doim backendda `order.total_amount`dan hisoblanadi — client hech qanday summa yuborolmaydi, chunki `/buyer/orders/{id}/pay` so'rovida umuman summa maydoni yo'q (Phase 7 §29)
21. Driver `AVAILABLE` bo'lishi uchun `verification_status == APPROVED` shart; `BUSY`/`ON_DELIVERY`dan `OFFLINE`ga to'g'ridan-to'g'ri o'tib bo'lmaydi (Phase 8 §3-4)
22. Delivery request uchun offer qabul qilish qatorni qulflab (`SELECT ... FOR UPDATE`) va statusni qayta tekshirib amalga oshiriladi — ikki driver bir vaqtda accept bossa faqat bittasi g'olib chiqadi, ikkinchisi `DELIVERY_ALREADY_ASSIGNED` oladi (Phase 8 §23)
23. Yetkazib berish kodi faqat SHA-256 hash sifatida saqlanadi, plaintext hech qachon DBga yozilmaydi — faqat bir marta, `IN_TRANSIT`ga o'tish notification'ida buyerga yuboriladi; noto'g'ri urinishlar sanaladi va `DELIVERY_CODE_MAX_ATTEMPTS`dan keyin bloklanadi (Phase 8 §33-34)
24. Driver o'z tayinlovini faqat `ASSIGNED`/`DRIVER_ARRIVED`dan bekor qila oladi (yuk olingandan keyin emas) — bekor qilinganda stock qaytarilmaydi (stock checkout paytida kamaygan, order o'zi bekor bo'lmayapti), faqat delivery qayta `SEARCHING`ga o'tadi va shu zahoti qayta qidiriladi (Phase 8 §51)
25. `FARMER_PAYOUT` order `COMPLETED` bo'lganda, `DRIVER_PAYOUT` esa delivery kodi to'g'ri tasdiqlanib delivery `DELIVERED` bo'lganda yoziladi — ikkalasi ham to'lov paytida emas, tegishli bosqich yakunlanganda (Phase 7 §31, Phase 8 §32)
26. Har bir order status o'zgarishi bitta DB transaction ichida `order_events` + `outbox_events` yozadi — transaction rollback bo'lsa ikkalasi ham hech qachon yaratilmagan bo'ladi; realtime WebSocket push esa faqat commit muvaffaqiyatli bo'lgandan keyin yuboriladi (Phase 9 spec §5, §12 pastda)
27. WebSocket kanaliga obuna bo'lish har doim avtorizatsiya tekshiruvidan o'tadi — buyer/farmer faqat o'z orderi, driver faqat o'ziga tayinlangan delivery, admin — cheklovsiz; `user:{id}` kanaliga faqat o'zi obuna bo'la oladi (Phase 9 spec §12, `WebSocketService.can_subscribe`)
28. Yetkazib berish kodi hech qachon outbox/event payloadiga yozilmaydi — faqat `IN_TRANSIT` notification'ida bir martalik, chunki plaintext kod generatsiya paytidan boshqa hech qayerda saqlanmaydi (hash'dan qayta tiklab bo'lmaydi); kechiktirilgan (async) worker orqali yuborish imkonsiz bo'lardi (Phase 9 spec §52)
29. Buyer driver joylashuvini faqat delivery faol bo'lganda ko'radi (`ASSIGNED`/`DRIVER_ARRIVED`/`PICKED_UP`/`IN_TRANSIT`) — `DELIVERED`/`CANCELLED`dan keyin yoki driver unassign bo'lganda location stream to'xtaydi (Phase 8 §45-46, Phase 9 spec §16 bilan mustahkamlangan)
30. Notification preference `in_app=false` bo'lsa ham order/driver eventlari uchun mavjud sinxron in-app yozuv to'xtatilmaydi (bu Phase 7/8'dan beri ishlayotgan, testlangan yo'l) — preference faqat `NotificationService.send_to_user()` orqali yaratiladigan yangi (masalan SLA warning) bildirishnomalarga va outbox workerning boshqa kanallariga (push/sms/email/telegram) taalluqli (Phase 9 spec §27)
31. To'lov `idempotency_key` orqali himoyalangan (`payments (buyer_id, idempotency_key)` unique) — bir xil key bilan qayta yuborilgan so'rov yangi to'lov yaratmaydi, mavjudini qaytaradi (Phase 10 spec §11)
32. `financial_transactions` immutable — hech qachon `UPDATE`/`DELETE` qilinmaydi (repository qatlamida bunday metodlar umuman yo'q); tuzatish faqat `LedgerService.reverse()` orqali — yangi, hisoblari almashtirilgan qator qo'shiladi va eskisining `status`i `REVERSED`ga o'tadi (Phase 10 spec §16, `docs/database.md` §13)
33. Farmer/driver earning avval wallet'ning `pending_balance`iga yoziladi (to'lov/DELIVERED paytida), order/delivery `COMPLETED` bo'lgandagina `available_balance`ga o'tadi; agar order to'lovdan keyin `CANCELLED` bo'lsa, hali release bo'lmagan pending earning qaytarib olinadi — lekin faqat shu order uchun haqiqatan ham `FARMER_EARNING` yozuvi mavjud bo'lsagina (`OrderStatusService._has_pending_farmer_earning` guard'i — to'lovsiz sinov/fixture orderlarni himoya qiladi, Phase 10 spec §23-24)
34. Wallet balansini o'zgartiruvchi har bir amal (`WalletService`ning barcha metodlari) avval `SELECT ... FOR UPDATE` bilan wallet qatorini qulflaydi — parallel so'rovlar bir xil balansni bir vaqtda o'zgartira olmasligi uchun (Phase 10 spec §26)
35. Payout so'ralganda summasi darhol `available_balance`dan yechiladi (`WalletService.debit_available`, admin tasdiqlashini kutmasdan) — shu birinchi chaqiruvning o'zi concurrency chegarasi bo'lib xizmat qiladi: ikkinchi parallel so'rov allaqachon kamaygan balansga qarab avtomatik `InsufficientBalance` bilan rad etiladi (Phase 10 spec §39)
36. Har bir to'langan order uchun `sum(BUYER_PAYMENT) == sum(FARMER_EARNING) + sum(DRIVER_EARNING) + sum(PLATFORM_COMMISSION)` — `ReconciliationService.check_order_balance()` tekshiradi (0.01 tolerantlik bilan), mos kelmasa `FINANCIAL_LEDGER_MISMATCH` (Phase 10 spec §68, `docs/database.md` §13)
37. Karta raqami, CVV yoki boshqa PCI-sezgir ma'lumotlar hech qachon DBga yozilmaydi — faqat provider tokeni/ID'si (`provider_payment_id`) saqlanadi (Phase 10 spec §65 DON'T DO)
38. Pul bilan bog'liq har qanday hisob-kitob faqat `Decimal`/`NUMERIC` orqali amalga oshiriladi, `float` hech qachon ishlatilmaydi; yagona yaxlitlash qoidasi — `round_money()` (`ROUND_HALF_UP`, 2 xona) — barcha joyda takrorlanmasdan shu bitta funksiya orqali (Phase 10 spec §63)
39. Admin panel endpointlariga kirish ikki xil token orqali mumkin — yangi `admin_access` (email+parol, granular permission tekshiruvi bilan) yoki eski `User(role=ADMIN)` access token (to'liq huquq, "grandfathered" — Phase 4-10'dan beri o'zgarmagan xatti-harakat); ikkalasi ham bir xil `AdminPrincipal(user, admin_user, permissions)`ga keladi, shu sabab `AdminAction`/`AuditLog` kabi yozuvlar har doim haqiqiy `users.id`ga bog'lanadi (Phase 11 spec §1, `docs/database.md` §14.1)
40. Har bir admin roli (`role_permissions`) migratsiya orqali bir marta seed qilinadi — kod ichida qattiq belgilangan (hardcoded) emas; MODERATOR moliyaviy endpointlarga, FINANCE_MANAGER esa driver/farmer tasdiqlashga kira olmaydi — bu permission separatsiyasi haqiqiy seed qilingan ma'lumotlar orqali tekshiriladi, taxmin qilingan emas (Phase 11 spec §76, `docs/database.md` §14.2)
41. Mahsulotning marketplace'da ko'rinishi ikkita mustaqil shartga bog'liq — `status == ACTIVE` (fermer nazorati, Phase 6) VA `moderation_status == APPROVED` (admin nazorati, Phase 11); ikkalasi ham bo'lishi shart, faqat bittasi yetarli emas (Phase 11 spec §16-17, `docs/database.md` §14.3)
42. `audit_logs` immutable — `AuditLogRepository`da `update`/`delete` metodlari umuman yo'q, faqat yangi qator qo'shiladi (Phase 11 spec §46, `financial_transactions`ning Phase 10'dagi immutability presedentiga o'xshash)
43. Platform sozlamalari (`platform_settings`) o'zgartirilganda — agar kalit "kritik" ro'yxatida bo'lsa (`commission_rate`, `driver_payout_percentage`, `min_payout_amount`) — audit log majburiy, eski va yangi qiymat bilan (Phase 11 spec §55)
44. Payout so'rovi darhol `available_balance`dan yechiladi (Phase 10 invariant #35 bilan bir xil), lekin endi buni istalgan admin roli emas, faqat `payouts.manage` permissioniga ega bo'lgan admin tasdiqlashi/rad etishi mumkin
45. Driver reassignment (admin tomonidan boshqa haydovchiga qayta tayinlash) faqat order status state machine'ning haqiqiy ruxsat etilgan yo'llari orqali amalga oshiriladi — orqaga qaytish (masalan DRIVER_ARRIVED'dan to'g'ridan-to'g'ri DRIVER_ASSIGNED'ga) yo'q, avval DRIVER_SEARCHING'ga qaytariladi (agar hali u yerda bo'lmasa), so'ng oldinga DRIVER_ASSIGNED'ga o'tkaziladi — xuddi driver o'zi bekor qilgandagi yo'l kabi (Phase 11 spec §24, Phase 8 spec §51 bilan bir xil mexanizm)
46. Checkoutda har bir order item uchun `StockReservation` yoziladi (`status=RESERVED`, `expires_at=now()+STOCK_RESERVATION_MINUTES`) — bu Phase 7'dan beri mavjud `available_quantity` kamayishining hisobga olinishi, yangi yozuv emas; to'lov muvaffaqiyatli bo'lsa `SOLD`ga, order bekor qilinsa yoki 15 daqiqa ichida to'lov kelmasa (worker orqali) `RELEASED`ga o'tadi — lekin order statusining o'ziga tegmaydi (Phase 12 spec §36-38, `docs/database.md` §15.2)
47. Mahsulot review qoldirish uchun order `COMPLETED` bo'lishi va review qoldirilayotgan `order_item` shu buyerning shu orderiga tegishli bo'lishi shart; bitta `order_item_id` uchun faqat bitta review — takroriy urinish `DUPLICATE_REVIEW` (Phase 12 spec §14-15)
48. `products.average_rating`/`review_count` har bir review yozilganda/o'zgartirilganda/o'chirilganda to'liq qayta hisoblanadi (`AVG`/`COUNT` so'rovi orqali) — increment/decrement mantiqi ishlatilmaydi, chunki bu float drift xatolariga olib kelishi mumkin (Phase 12 spec §14-15, `docs/database.md` §15.3)
49. "Notify me" obunasi (`product_stock_alerts`) mahsulot qayta stockga tushganda bir marta xabar beradi (`notified_at` belgilanadi); mahsulot yana tugab qolsa `notified_at` `NULL`ga qaytariladi, shunda keyingi safar qayta to'ldirilganda yana xabar beriladi (Phase 12 spec §52-53)
50. Olib ketish kodi (`orders.pickup_code_hash`) faqat `DeliveryMethod.PICKUP` buyurtmalari uchun, farmer buyurtmani `READY_FOR_PICKUP`ga o'tkazganda generatsiya qilinadi — faqat SHA-256 hash saqlanadi, plaintext bir marta buyerga notification orqali yuboriladi (Phase 8'dagi delivery_code bilan bir xil pattern); noto'g'ri urinishlar sanaladi va `PICKUP_CODE_MAX_ATTEMPTS`dan keyin bloklanadi (Phase 12 spec §69-70)
51. Bir nechta fermerdan iborat OrderGroup uchun `POST /buyer/order-groups/{id}/pay` (yoki `/checkout/{id}/confirm`) barcha to'lanmagan orderlarni bitta buyer amalida to'laydi, lekin har bir order alohida `Payment` va ledger yozuvlariga ega bo'lishda davom etadi — allaqachon to'langan orderlar qayta to'lanmaydi (Phase 12 spec §22, §68)
52. `checkout_sessions` alohida jadval sifatida qo'shilmagan — `OrderGroup` `PENDING` holatida turgan payt already "checkout session"ning o'zi; `POST /checkout`/`GET /checkout/{id}`/`POST /checkout/{id}/confirm` mavjud `CheckoutService`/`PaymentService` metodlarining yupqa (thin) alias'lari, alohida ma'lumotlar modeli emas (Phase 12 spec §56, `docs/database.md` §15.1)
53. Driver `AVAILABLE` bo'lishi uchun endi tasdiqlangan holat yetarli emas — kamida bitta faol, hujjatlari muddati o'tmagan transport vositasi ham shart (`DriverService.set_status()`); aks holda `NO_ACTIVE_VEHICLE` (Phase 13 spec §86, `docs/database.md` §16.1)
54. Bir driver biror taklifni rad etsa, u shu so'rov (delivery request) uchungina emas — `driver_reject_cooldown_seconds` davomida umuman **hech qanday** yangi taklif olmaydi (`driver_cooldowns` jadvali orqali); bu allaqachon mavjud "shu so'rovga qayta taklif qilinmaydi" qoidasidan mustaqil, qo'shimcha cheklov (Phase 13 spec §27-28, `docs/database.md` §16.2)
55. Haydovchiga taklif ko'rsatilganda, u to'liq yetkazib berish narxini emas — o'zining haqiqiy ulushini (`driver_earning`) ko'radi, va bu son qabul qilingandan keyin haqiqatan to'lanadigan summadan hech qachon farq qilmaydi, chunki ikkalasi ham bitta `driver_payout_split()` funksiyasidan hisoblanadi (Phase 13 spec §33-35, `docs/database.md` §16.4)
56. `DeliveryRequestStatus.FAILED` — qidiruv urinishlari tugagan va vaqt oralig'i (`driver_search_stale_minutes`) o'tgan so'rov uchun yagona yakuniy "muvaffaqiyatsiz" holat; order statusining o'ziga tegmaydi, faqat buyerga xabar beriladi va ikkita yo'l ochiladi — qayta qidirish (`retry_driver_search`) yoki bekor qilish (Phase 13 spec §67-68, `docs/database.md` §16.6)
57. `OrderStatus.DRIVER_SEARCHING`dan `CANCELLED`ga o'tish faqat haydovchi qidiruvi haqiqatan `FAILED` bo'lgandagina ruxsat etiladi (`OrderService._delivery_search_failed()` orqali) — o'zi hali `SEARCHING`da davom etayotgan buyurtmani buyer bekor qila olmaydi (Phase 13 spec §67-68)
58. Shikoyat (`complaints`) qoldirilganda `against_user_id` (ayblanayotgan haydovchi) va `created_by_user_id` (buyer) hech qachon client'dan qabul qilinmaydi — ikkalasi ham serverda, buyurtma egaligi va joriy/oxirgi tayinlangan haydovchi orqali aniqlanadi (`DriverComplaintCreate`, IDOR himoyasi — Phase 13 spec §57, `docs/database.md` §16.7)
59. Delivery chat faqat ikki tomon — buyer va shu deliverygа joriy tayinlangan haydovchi — o'rtasida ishlaydi, va delivery yakunlangandan (`DELIVERED`/`CANCELLED`/`FAILED`) keyin faqat o'qish uchun qoladi; qayta tayinlangan (reassign qilingan) sobiq haydovchi kirish huquqini darhol yo'qotadi (Phase 13 spec §58-59, `docs/database.md` §16.5) — **Phase 14'da `delivery_messages` umumiy `conversations`/`messages` tizimiga ko'chirildi (§17), lekin shu ikki qoida (ishtirokchi cheklovi, yakunlangandan keyin faqat o'qish) o'zgarmasdan saqlanib qoldi, endi §17'dagi #60/#63 invariantlarning bir ko'rinishi sifatida**
60. `Conversation` yozuvlari lazy get-or-create qilinadi — bitta (type, order_id/delivery_id) juftligi uchun bir nechta parallel so'rov kelsa ham faqat bitta `Conversation` qatori yaratiladi (`ConversationService.get_or_create()` unique-constraint asosidagi race guard bilan); ishtirokchi bo'lish huquqi har doim serverda tekshiriladi — order/delivery egaligi yoki joriy tayinlanish orqali, hech qachon client'dan qabul qilinmaydi (Phase 14 spec §5-8)
61. Bloklash (`user_blocks`) faol (hali `COMPLETED`/`CANCELLED` bo'lmagan) buyurtmaga bog'liq suhbatda kuchga kirmaydi — blok faqat allaqachon yakunlangan yoki buyurtmasiz suhbatlarda xabar yuborishni to'sadi, chunki blok hali davom etayotgan tranzaksiyaning yagona aloqa kanalini kesib qo'ymasligi kerak (Phase 14 spec §23, `docs/database.md` §17.3)
62. Suhbatning yozish huquqi (`is_writable`) alohida saqlanadigan holat emas — har safar `conversation.status == ACTIVE` va (agar `order_id` bo'lsa) shu buyurtma holati `COMPLETED`/`CANCELLED` emasligi asosida jonli hisoblanadi; bu order state machine'ga hech qanday bog'liqlik qo'shmaydi (Phase 14 spec §15, `docs/database.md` §17.2)
63. Xabar o'qilganlik holati (SENT/DELIVERED/READ) alohida jadvalda saqlanmaydi — har bir suhbatda bir vaqtning o'zida ikkitadan ortiq faol ishtirokchi bo'lmagani uchun (support uchun ham — bitta foydalanuvchi + bitta joriy admin), `conversation_participants.last_read_at` yagona o'zi barcha xabarlarning holatini aniqlaydi, o'qish vaqtida hisoblanadi (`MessageService.message_status()`) (Phase 14 spec §14, `docs/database.md` §17.1)
64. To'rtta "kritik" bildirishnoma turi (`PAYMENT_SUCCESS`/`PAYMENT_FAILED`/`REFUND_COMPLETED`/`SECURITY_ALERT`) hech qanday foydalanuvchi sozlamasi (global yoki turga xos) orqali o'chirilmaydi — buni o'chirishga urinish `CriticalNotificationTypeError` bilan rad etiladi, tekshiruv ham yozish, ham o'qish qatlamida amalga oshiriladi (Phase 14 spec §29-30, `docs/database.md` §17.4)
65. OTP endi `use_case` (LOGIN/PHONE_VERIFICATION/PASSWORD_RESET/PHONE_CHANGE/DELIVERY_CONFIRMATION) bo'yicha nomlanadi (Redis kaliti `otp:{use_case}:{phone}`) — bir xil telefon raqami uchun ikkita mustaqil oqim (masalan PHONE_CHANGE va LOGIN) bir-biriga xalaqit bermaydi (Phase 14 spec §31-33, `docs/database.md` §17.7)
66. Parolni tiklash (`/admin/auth/password/reset-*`) faqat `AdminUser` uchun mavjud — oddiy `User`larda umuman parol maydoni yo'q (telefon+OTP autentifikatsiya Phase 3'dan beri), shuning uchun spec'ning umumiy `/auth/password/reset-*` yo'li ularga arxitektura jihatidan qo'llanilmaydi va ataylab qurilmagan (Phase 14 spec §73-75, `docs/database.md` §17.7)
67. Support ticket'ning ichki eslatmalari (`support_ticket_notes`) foydalanuvchiga ko'rinadigan hech qanday endpoint bilan bog'lanmagan, butunlay alohida jadval/repository/schema — bu bayroq (flag) emas, strukturaviy kafolat, shunda kelajakdagi so'rov xatosi hech qachon ichki eslatmani foydalanuvchiga oshkor qila olmaydi (Phase 14 spec §54-55, `docs/database.md` §17.5)
68. Support ticket SLA muddati (`sla_due_at`) `support_sla_{priority}_minutes` konfiguratsiyasidan yaratilganda hisoblanadi va `admin_set_priority()` chaqirilganda **qayta boshlanadi** (yig'ilib bormaydi); muddati o'tgan va hali eskalatsiya qilinmagan ticket'lar 5 daqiqada bir marta ishlaydigan worker orqali bitta daraja yuqoriga eskalatsiya qilinadi (LOW→NORMAL→HIGH→URGENT, URGENT o'zgarmaydi) (Phase 14 spec §48-50, `docs/database.md` §17.5)
69. Haydovchi/admin qayta tayinlanganda (reassign), suhbatdagi eski ishtirokchi qatori o'chirilib, yangisi qo'shiladi (`ConversationService._sync_driver_participant()` / `SupportService._ensure_admin_participant()`) — bu Phase 13'da haydovchi uchun o'rnatilgan naqshning admin uchun umumlashtirilgani, natijada qayta tayinlangan sobiq tomon chatga kirish huquqini darhol yo'qotadi (Phase 14 spec §9, `docs/database.md` §17.5)
70. Analytics event yozish idempotent — bir xil `event_id` bilan ikki marta chaqirilsa, ikkinchi chaqiruv mavjud qatorni qaytaradi, dublikat yaratmaydi (SAVEPOINT orqali, chaqiruvchi tranzaksiyaning boshqa yozuvlariga ta'sir qilmasdan) (Phase 15 spec §4, `docs/database.md` §18.1)
71. GMV faqat `COMPLETED` holatidagi orderlarning `total_amount` yig'indisi — boshqa hech qanday holatdagi order hisobga olinmaydi; Revenue esa order jadvalidan emas, `financial_transactions` ledgeridan (`PLATFORM_COMMISSION` turi) hisoblanadi — ikkalasi mustaqil manbalardan, kelishmovchilikni aniqlash uchun ataylab (Phase 15 spec §6-7, invariant #73)
72. Haydovchi `AVAILABLE` holatiga o'tganda `DriverSession` ochiladi, `OFFLINE` holatiga o'tganda yopiladi va `duration_seconds` hisoblanadi — bu "onlayn soatlar" va haqiqiy foydalanish (utilization = faol yetkazish vaqti / onlayn vaqt) uchun yagona manba (Phase 15 spec §14-15, `docs/database.md` §18.2)
73. Kunlik moliyaviy solishtirish (`financial_daily_metrics`) har kuni order-asoslangan GMV (`daily_analytics`) bilan ledger-asoslangan GMVni solishtiradi; farq `reconciliation_tolerance_uzs` dan oshsa, CRITICAL darajali `AnalyticsAlert` (`RECONCILIATION_ERROR`) yaratiladi — bu ikki mustaqil hisoblash usulini birlashtirish yoki birini o'chirish o'rniga, ularning kelishuvini doimiy kuzatib borish qarori (Phase 15 spec §52, `docs/database.md` §18.3)
74. Manzil (`Address`) yaratilganda `region_id` matn-asoslangan moslashtirish orqali aniqlanadi (`RegionResolver`) — moslik topilmasa `region_id` `NULL` qoladi (bu holat saqlanadi, standart qiymatga majburlanmaydi); hudud bo'yicha agregatsiya so'rovlari esa moslashmagan manzillarni `NULL`ni maxsus holat sifatida ishlamasdan, seed qilingan "Noma'lum" (`UNK`) hudud qatoriga jamlaydi (Phase 15 spec §26, `docs/database.md` §18.4)
75. Bekor qilish sababi normalizatsiyasi (`BUYER_CANCELLED`/`FARMER_CANCELLED`/`DRIVER_CANCELLED`/`NO_DRIVER`/`PAYMENT_FAILED`/`SYSTEM_CANCELLED`/`OTHER`) va to'lov muvaffaqiyatsizligi tasnifi (`INSUFFICIENT_FUNDS`/`BANK_ERROR`/`TIMEOUT`/`CANCELLED`/`PROVIDER_ERROR`/`UNKNOWN`) hech qachon alohida ustun sifatida saqlanmaydi — ikkalasi ham mavjud `CancellationReason`/`DriverCancellationReason`/`PaymentAttempt.error_code` ustida hisobot vaqtida hisoblanadigan sof funksiyalar (Phase 15 spec §11, §48, `docs/database.md` §18.7)
76. Katta hajmdagi eksportlar (CSV/XLSX) sahifalab (`export_chunk_size` qatordan) generator orqali oqim sifatida yoziladi — butun natija to'plami hech qachon bitta ro'yxatga yig'ilmaydi, shuning uchun 100,000+ qatorli eksport xotira muammosiga olib kelmaydi (Phase 15 spec §98, §106, `docs/database.md` §18.6)
77. Rejalashtirilgan hisobot (`ScheduledReport`) muddati kelganda `ReportExport` qatorini yaratadi va mavjud `jobs.report_export` ishini navbatga qo'yadi — xuddi admin qo'lda so'ragandek; `next_run_at` chastota bo'yicha oldinga suriladi, shuning uchun bir xil jadval bir vaqtning o'zida ikki marta ishga tushmaydi (Phase 15 spec §71-72, `docs/database.md` §18.6)
78. Barcha yangi Phase 15 kunlik/soatlik agregatsiya (`daily_entity_metrics`, `hourly_metrics`, peak-hours/peak-days) Toshkent mahalliy vaqti bo'yicha kun/soat chegaralarini hisoblaydi (`app/utils/timezone.py`) — saqlash hamon UTC'da, faqat guruhlash Toshkent-mahalliy; mavjud Phase 11 `daily_analytics` worker va `DriverEarningsService.today_earnings()`/`earnings()` esa o'zining asl UTC-kun konvensiyasida qoladi, ataylab o'zgartirilmagan (Phase 15 spec §94, `docs/database.md` §18.8)
79. Haydovchining davr bo'yicha daromadi (`/driver/analytics/earnings` — bugun/hafta/oy/yil/barcha vaqt) ledgerdan (`financial_transactions`) hisoblanadi, eski `transactions` jadvalidan emas — bu Phase 15'ning yangi, qo'shimcha metodi (`DriverEarningsService.earnings_by_period()`), mavjud `earnings()`/`today_earnings()` o'zgarishsiz qoladi (Phase 15 spec §16, `docs/database.md` §18.8)

## 9. Product & Cart (Phase 6)

**Mahsulot statuslari:** `DRAFT` (hali e'lon qilinmagan) → `ACTIVE` (marketplace'da ko'rinadi) →
`OUT_OF_STOCK` (miqdor tugagan, avtomatik) / `INACTIVE` (fermer tomonidan yopilgan yoki
buyurtma tarixi borligi uchun soft-delete o'rniga). `ACTIVE` bo'lish sharti — invariant #12.

**Qidiruv/filter:** `GET /products` PostgreSQL full-text search (`to_tsvector('simple', ...)`,
`products.search_vector` generated column, `docs/database.md` §3/§8) + narx/miqdor/birlik/
shahar-tuman/yetkazib berish-olib ketish/fermer reytingi filtrlari + `ST_DWithin` orqali
radius qidiruv (`lat`+`lng`+`radius_km`) bilan birlashadi. Faqat `ACTIVE` mahsulotlar chiqadi.

**O'xshash mahsulotlar** (`GET /products/{slug}/similar`) — bir xil kategoriya, bir xil fermer,
narxi ±20% oralig'ida, yoki bir xil shahar bo'yicha tanlanadi; AI/ML modeli ishlatilmaydi (spec §30).

**Savat (cart):** bitta buyer — bitta doimiy `cart`, muvaffaqiyatli checkoutdan keyin
tozalanadi (§11). Bir xil mahsulot ikkinchi marta qo'shilsa, xato bermaydi — miqdorlar
qo'shiladi (combine). Ko'p fermerdan mahsulot bitta savatda bo'lishi mumkin
(`farmers_count`); checkout har bir fermer uchun alohida `order` yaratadi (§11).

## 10. Checkout & Payment (Phase 7)

**Checkout oqimi** (`CheckoutService.checkout()`, `POST /buyer/checkout`, `docs/api.md` §6):

```
Cart tekshiriladi (bo'sh emasligi)
  → Mahsulotlar ID bo'yicha qulflanadi (SELECT ... FOR UPDATE, invariant #17)
  → Har bir cart item validatsiya qilinadi (13 tekshiruv, docs/api.md §6)
  → Fermer bo'yicha guruhlanadi
  → OrderGroup yaratiladi (group_number = "GRP-XXXXXXXXXX")
  → Har guruh uchun Order yaratiladi (order_number = "{group_number}-A", "-B", ...)
  → OrderItemlar yaratiladi (product snapshot bilan)
  → Stock kamaytiriladi (available_quantity -= quantity; 0 bo'lsa OUT_OF_STOCK)
  → AGROSOTIB_DRIVER bo'lsa DeliveryRequest yaratiladi (status=SEARCHING)
  → ORDER_CREATED (buyer) / NEW_ORDER (farmer) bildirishnomalari
  → Cart tozalanadi
  → COMMIT (bitta marta, hammasi yoki hech narsa — invariant #16)
```

**Pickup manzilini aniqlash** (`CheckoutService._resolve_pickup_address`): mahsulotning
`farm.address`i bo'lsa o'sha ishlatiladi; bo'lmasa fermerning istalgan boshqa xo'jaligining
manzili; u ham bo'lmasa fermerning shaxsiy (user) manzili (`is_default` ustunlik bilan); hech
biri topilmasa `FARMER_ADDRESS_NOT_FOUND` — fermer sotishdan oldin kamida bitta manzilga ega
bo'lishi kerak.

**Yetkazib berish narxi va masofa:** `AGROSOTIB_DRIVER` tanlanganda pickup va buyer manzili
orasidagi masofa PostGIS `ST_Distance` orqali hisoblanadi (`docs/database.md` §7,
`AddressRepository.distance_km`), so'ng `DeliveryFeeService` MVP formulasi bilan
(`docs/business-logic.md` §5) yetkazib berish narxi topiladi.

**Platform fee** — har bir order uchun `CommissionService` orqali `subtotal *
PLATFORM_COMMISSION_RATE` (§6) hisoblanadi va `order.platform_fee`ga yoziladi.

**To'lov (`PaymentService`, mock provider):** checkout orderni `PENDING` holatda yaratadi —
to'lov alohida `POST /buyer/orders/{id}/pay` orqali amalga oshiriladi. Muvaffaqiyatli to'lov:
`Payment.status=PAID`, `BUYER_PAYMENT` + `PLATFORM_COMMISSION` tranzaksiyalari ledgerga
yoziladi, order `PENDING → CONFIRMED`ga o'tadi. Muvaffaqiyatsiz to'lov: `Payment.status=FAILED`,
order `PENDING`da qoladi — buyer `POST /.../payment/retry` orqali qayta urinishi mumkin.
`FARMER_PAYOUT` tranzaksiyasi esa to'lov paytida emas, order `COMPLETED` bo'lganda yoziladi
(`OrderStatusService`) — farmer to'lovni buyurtma yakunlanganda oladi, pul kelgan zahoti emas.

**Order Group status** (`OrderGroupStatus`, `docs/database.md` §7) — har bir order
transitiondan keyin `OrderStatusService.recompute_group_status()` orqali qayta hisoblanadi:
barcha order `PENDING` bo'lsa → `PENDING`; barchasi `COMPLETED` → `COMPLETED`; barchasi
`CANCELLED` → `CANCELLED`; barchasi terminal holatda lekin aralash (masalan 2 ta
`COMPLETED` + 1 ta `CANCELLED`) → `PARTIALLY_COMPLETED`; aks holda → `PROCESSING`.

**Idempotentlik** (spec §45) — `POST /buyer/checkout` `Idempotency-Key` headerini
qo'llab-quvvatlaydi: `order_groups (buyer_id, idempotency_key)` unique constraint orqali,
bir xil key bilan qayta yuborilgan so'rov yangi guruh yaratmasdan birinchi muvaffaqiyatli
javobni qaytaradi.

## 11. Rating ✅ (Phase 8)

- Hozircha faqat **Buyer → Farmer** va **Buyer → Driver** amalga oshirilgan (`RatingService`,
  `POST /ratings`) — Farmer → Driver keyingi bosqich uchun qoldirilgan (spec ikkalasini ham
  tilga oladi, lekin faqat buyer-tomon rating endpoint aniq so'ralgan)
- Faqat order `COMPLETED` bo'lgandan keyin baholash mumkin (`GET /ratings/ratable/{order_id}`
  orqali kim baholanishi mumkinligi va allaqachon baholanganmi ko'rsatiladi)
- Driver nishoni faqat shu order bo'yicha yakunlangan (`completed_at IS NOT NULL`)
  `driver_assignments` yozuvi orqali aniqlanadi — `to_user_id` client'dan qabul qilinmaydi
  (IDOR himoyasi, `target: "FARMER"|"DRIVER"` yuboriladi, xolos)
- 1-5 yulduz + ixtiyoriy izoh (`review`); bir order uchun bir target faqat bir marta baholanadi
  (`ratings` jadvalining `uq_ratings_order_from_to` unique constraint'i, `docs/database.md` §3)
- Baholangan tomonning `rating`i (`farmer_profiles.rating` yoki `driver_profiles.rating`) har
  yangi baholashdan keyin sinxron qayta hisoblanadi (`RatingRepository.average_for_user`,
  barcha shu userga tegishli ratinglarning o'rtachasi)

## 12. Realtime, event system va fon vazifalar ✅ (Phase 9)

### 12.1 Event system + outbox pattern

`OrderStatusService.transition()` — Phase 7'dan beri har bir order status o'zgarishi o'tadigan
yagona joy — endi shu bitta chaqiruv ichida uchta narsani qiladi (`EventService.
emit_order_event`, `backend/app/services/event_service.py`):

```
1. order.status yangilanadi, order_status_history yoziladi (Phase 7, o'zgarmagan)
2. order_events'ga bitta audit-log qatori qo'shiladi (event_id = qator UUID'i)
3. outbox_events'ga PENDING qator qo'shiladi (bir xil transactionda)
4. Session.info'ga (channel, payload) juftliklari bufferlanadi — hali yuborilmaydi
5. Chaqiruvchi servis db.commit() qiladi
6. after_commit hook (app/core/realtime_hooks.py) bufferlangan eventlarni WebSocket orqali
   yuboradi — FAQAT shu yerda, va faqat commit muvaffaqiyatli bo'lsagina
```

Bu ikki xil kafolat beradi: **audit/fan-out** uchun `order_events`+`outbox_events` durable (bir xil
transaction — rollback bo'lsa ikkalasi ham yo'q, invariant #26), **realtime push** uchun esa
`after_commit` hook orqali — chaqiruvchi metod (`accept_order`, `mark_ready`, `DeliveryService.
complete`, va hokazo — 6 ta servis, ~15 ta chaqiruv joyi) `async` bo'lishi yoki qo'shimcha qadam
eslab qolishi shart emas.

**Nima uchun in-app notification hali ham sinxron?** Checkout/payment/order/driver-offer/delivery
servislaridagi mavjud `NotificationService.create()` chaqiruvlari (Phase 7-8'dan beri ishlab
turgan, testlangan) o'zgartirilmadi — ular darhol yozadi. Outbox worker'ning vazifasi shu ustiga
qo'shiladigan narsa: **durable, retry-lanadigan fan-out** foydalanuvchining boshqa kanallariga
(push/SMS/email/telegram, §12.3) — allaqachon ishlayotgan yo'lni takrorlamaslik uchun ataylab shunday
ajratilgan. Yagona istisno — `DELIVERY_DELAY_WARNING` (§12.4): uning sinxron yaratuvchisi yo'q, shu
sabab uning in-app qatori ham outbox worker orqali (`InAppNotificationProvider`) yaratiladi.

### 12.2 WebSocket

`GET /api/v1/ws?token=...&channels=...` — generic endpoint, istalgan rol. JWT query paramda
(brauzer WebSocket API so'rov headerini o'zgartira olmaydi). Ulanish avtomatik `user:{own_id}`
kanaliga obuna bo'ladi; boshqa kanallarga (`order:{id}`, `delivery:{id}`, `driver:{id}`) `channels`
query param yoki ulangandan keyingi `{"action":"subscribe","channel":"..."}` xabari orqali obuna
so'raladi — har biri `WebSocketService.can_subscribe()` orqali tekshiriladi (invariant #27).
`GET /api/v1/ws/driver` — Phase 8'ning driver-only endpointi, mavjud driver frontend uchun
o'zgarishsiz qoldirilgan (`driver:{own_id}`ga obuna bo'lishning ekvivalenti).

Ulanishlar bitta process ichidagi in-memory registry'da (`app/core/ws_manager.py::
ConnectionManager`) — ko'p instance'ga scale qilish Redis pub/sub talab qiladi (joylashuv keshi
kabi, allaqachon Redis ishlatilmoqda), amalga oshirilmagan, lekin izchil hujjatlashtirilgan
(`app/core/ws_manager.py` module docstring'i). Sinxron servis kodi (deyarli barcha service layer)
`asyncio.run_coroutine_threadsafe` orqali (FastAPI startup'da ushlab qolingan event loop bilan)
async WebSocket yuborishga ko'priklanadi — `broadcast_threadsafe()`.

### 12.3 Notification tizimi

`NotificationPreference` (default: in-app/push/email=yoqilgan, sms/telegram=o'chirilgan) har bir
userning kanal tanlovini saqlaydi. Provider abstraction (`app/services/notification_providers.py`):
`InAppNotificationProvider` (haqiqiy, DB yozadi — faqat sinxron yo'li yo'q eventlar uchun, §12.1),
`Push`/`Sms`/`Email`/`TelegramNotificationProvider` (mock/log-only — MVP, real integratsiya keyingi
bosqich, spec §66 DON'T DO). Outbox worker (`workers/outbox_worker.py`, `jobs.outbox_processor`
Celery task) har bir claim qilingan eventni tegishli foydalanuvchi(lar)ning yoqilgan kanallariga
fan-out qiladi — muvaffaqiyatsizlik `OutboxService.mark_failed()` orqali backoff bilan qayta
uriniladi (`OUTBOX_RETRY_SECONDS`=30/60/120/300s), `OUTBOX_MAX_ATTEMPTS`dan keyin `FAILED`
(`GET /admin/events/failed` orqali ko'rinadi).

Push device tokenlari `user_devices`da (`PushService`) — bitta user bir nechta qurilmani (telefon +
laptop + brauzer) alohida token bilan ro'yxatdan o'tkaza oladi; logout faqat o'sha bitta qurilmani
`is_active=false` qiladi (o'chirmaydi — tarix sifatida qoladi), boshqa qurilmalarga tegmaydi.

### 12.4 SLA monitoring va eslatmalar

`RealtimeService.check_sla_breaches()` (`workers/delivery_sla_worker.py`, `jobs.delivery_sla_check`)
`ASSIGNED`/`DRIVER_ARRIVED`/`PICKED_UP`/`IN_TRANSIT` bosqichida
`SLA_DRIVER_ASSIGNMENT_TIMEOUT_MINUTES`(10)/`SLA_PICKUP_TIMEOUT_MINUTES`(20)/
`SLA_DELIVERY_TIMEOUT_MINUTES`(90)dan uzoq turgan delivery'larni topadi va har biriga
`DELIVERY_DELAY_WARNING` outbox eventi yaratadi — bu ops-monitoring signali, barcha faol
adminlarga yuboriladi (driverga emas). `workers/notification_worker.py`
(`jobs.delivery_reminders`) esa xuddi shu chegaralarni ishlatib, **driverning o'ziga**
`DELIVERY_REMINDER` eslatmasini yuboradi — ikkala worker bir xil `sla_deadline_for()` funksiyasini
ishlatadi, chegaralar hech qachon bir-biridan farq qilmaydi.

### 12.5 ETA, xarita va joylashuv

`EtaService` (`SimpleRoutingProvider` ustidan yupqa qatlam) masofa/ETA hisoblaydi va
`LOCATION_STALE_SECONDS`(45)dan eski fixni "stale" deb belgilaydi — buyer UI'da "joylashuv
yangilanmoqda..." ko'rsatish uchun. `MapProvider` interfeysi + `OsmMapProvider`
(`app/services/map_service.py`) — OpenStreetMap tile shablon + pickup/destination/driver
markerlar qaytaradi; haqiqiy interaktiv xarita render qilish frontendda Phase 11 (Maps)
doirasida. Ikkinchi breadcrumb jadvali `driver_location_history` (delivery-scoped, `driver_locations`
dan farqli — `docs/database.md` §6) `LOCATION_HISTORY_RETENTION_DAYS`(30) dan eski qatorlarni
`workers/location_cleanup_worker.py` orqali tozalaydi.

### 12.6 Chat — Phase 13'da tor shaklda, Phase 14'da umumiy tizimga birlashtirildi

Bu bo'lim avval "hozircha qo'llanilmaydi" deb belgilangan edi (Phase 9 spec §46-47), so'ng
Phase 13'da buyer↔driver uchun tor, `delivery_request_id`ga to'g'ridan-to'g'ri bog'langan
`delivery_messages` jadvali sifatida amalga oshirildi ("umumiy 'suhbat' tushunchasi kerak
emas" degan asosda). Phase 14 spec'i aynan shu umumiy `conversations`/
`conversation_participants`/`messages` modelini to'rtta suhbat turi (BUYER_FARMER/
BUYER_DRIVER/FARMER_DRIVER/SUPPORT) uchun talab qildi — ikkitasi (BUYER_DRIVER va SUPPORT)
allaqachon mavjud, tor jadvallar orqali yopilgan edi. Ikkita parallel, ma'no jihatdan bir xil
chat tizimini saqlash o'rniga, Phase 14 `delivery_messages`ni ham, `support_ticket_messages`ni
ham butunlay chiqarib tashladi va barcha to'rt turni bitta `messages` jadvaliga birlashtirdi
(`docs/database.md` §17). Ishtirokchi (buyer/driver/farmer/admin) huquqi hamon mavjud "kim buni
ko'ra oladi" qoidalaridan qayta foydalanadi — endi `ConversationService`/`SupportService`ning
ishtirokchi-almashtirish (participant-swap) mexanizmi orqali. Chat, buyurtma/delivery
yakunlangandan keyin (COMPLETED/CANCELLED yoki DELIVERED/CANCELLED/FAILED) faqat o'qish uchun
bo'lib qolish qoidasi o'zgarishsiz saqlanib qoldi, endi `ConversationService.is_writable()`da
umumiy tarzda hisoblanadi (§17.2, invariant #62). Real vaqtli push endi `conversation:{id}`
WebSocket kanali orqali yuboriladi. **Masking/proxy qo'ng'iroq arxitekturasi hali ham
qo'shilmagan** — spec buni "MVP: oddiy contact action" deb belgilagan, va hozircha na buyer,
na driver uchun telefon raqamini ochish (contact-reveal) amali umuman mavjud emas, shuning
uchun mask qiladigan narsaning o'zi yo'q (`docs/database.md` §16.5, §16.9, §17).

### 12.7 Background jobs (Celery — `app/core/celery_app.py`)

| Job | Vazifa |
|---|---|
| `offer_expiration_job` | `DRIVER_OFFER_TIMEOUT_SECONDS`dan (30s) keyin `SENT` takliflarni `EXPIRED` qiladi, `OFFER_EXPIRED` realtime event yuboradi, tegishli driverlarning `acceptance_rate`ini qayta hisoblaydi, batch bo'shab qolgan so'rovlar uchun qayta qidiradi |
| `driver_search_retry_job` | Hali `SEARCHING` bo'lgan so'rovlarni `DRIVER_SEARCH_RETRY_SECONDS` (30/60/120s) oralig'ida qayta qidiradi, `DRIVER_SEARCH_MAX_ATTEMPTS`gacha |
| `outbox_processor` (Phase 9) | PENDING outbox qatorlarni claim/process/retry (§12.1/§12.3) |
| `delivery_sla_check` (Phase 9) | `DELIVERY_DELAY_WARNING` (§12.4, admin-facing) |
| `delivery_reminders` (Phase 9) | `DELIVERY_REMINDER` (§12.4, driver-facing) |
| `location_cleanup_job` | Ikkala breadcrumb jadvalini (`driver_locations` + Phase 9'ning `driver_location_history`) tozalaydi (standart 30 kun) |

Beat jadvali (`celery_app.conf.beat_schedule`) — outbox/offer-expiration har 5-10s, driver-search
retry har 30s, SLA/eslatmalar har 2-5 daqiqa, location cleanup kuniga bir marta. Arxitektura to'liq
tayyor (`celery -A app.core.celery_app worker --beat` bilan ishga tushiriladi), lekin bu loyihaning
o'z tekshiruvi doirasida worker ishga tushirilmagan — Redis/Postgres talab qiladigan boshqa har
qanday kod kabi (`docs/database.md` §11); har bir job funksiyasi to'g'ridan-to'g'ri
`db`/`fake_redis` fixture'lari bilan test qilingan (`backend/tests/test_*_worker.py`).

## 13. Payment, Wallet & Financial Ledger (Phase 10)

### 13.1 Ikki xil ledger — nega ikkalasi ham mavjud

Phase 7-9'dagi oddiy `transactions` jadvali (§6, `docs/database.md` §5) o'zgarishsiz qoldirildi —
uning 4 ta mavjud yozuv joyi (payment_service.py ×2, order_status_service.py ×1,
delivery_service.py ×1) va uning 2 ta o'quvchisi (`farmer_service.get_dashboard()`,
`driver_earnings_service.py`) hech narsa buzilmasligi uchun teginilmadi. Phase 10'ning barcha yangi
talablari (wallet, payout, refund, reconciliation, admin finance dashboard) esa faqat yangi
`financial_transactions`+`wallets` tizimidan o'qiydi — bu ikkalasi parallel yoziladi, lekin faqat
ikkinchisi "source of truth" hisoblanadi (`docs/database.md` §13).

### 13.2 Pul oqimi formulalari

```
Buyer to'lovi   = product_subtotal + delivery_fee + platform_fee
platform_fee    = round_money(product_subtotal * PLATFORM_COMMISSION_RATE)   # masalan 5%
farmer_earning  = product_subtotal - round_money(product_subtotal * PLATFORM_COMMISSION_RATE)
```

**Misol** (`PLATFORM_COMMISSION_RATE=0.05`, `product_subtotal=1 000 000`):
```
platform_fee (buyer to'laydigan) = 50 000
farmer_earning                   = 950 000
```

Yetkazib berish tomonida (`AGROSOTIB_DRIVER`):
```
driver_share     = round_money(delivery_fee * DRIVER_PAYOUT_PERCENTAGE)   # default 85%
platform_margin  = delivery_fee - driver_share
```

**Misol** (`delivery_fee=70 000`, `DRIVER_PAYOUT_PERCENTAGE=0.85`):
```
driver_share     = 59 500
platform_margin  = 10 500
```

`driver_payout_split()` (`commission_service.py`) bitta joyda hisoblaydi — `DeliveryService.
complete()` shu funksiyani chaqiradi, ikkinchi mustaqil formula yo'q (drift bo'lmasligi uchun,
§5'dagi delivery-narx formulasi bilan bir xil tamoyil).

**Muhim eslatma — ikki karra komissiya (bilib turib qoldirilgan, tuzatilmagan):** Yuqoridagi
`Buyer to'lovi` formulasi `checkout_service.py`da (Phase 7, bu bosqichda o'zgartirilmagan)
`product_subtotal`ga commission-ekvivalent `platform_fee`ni **qo'shib** oladi, farmer_earning esa
**alohida** xuddi shu komissiyani `product_subtotal`dan **ayiradi** — natijada platforma har bir
order uchun nominal stavkaning taxminan 2 barobarini ushlab qoladi (masalan yuqoridagi misolda:
buyer 1 050 000 to'laydi, farmer 950 000 oladi, platforma 100 000 (nominal 50 000 o'rniga)
saqlaydi). Bu Phase 10 spec'ning o'z misolidan (1 070 000 = 1 000 000+70 000+50 000, farmer
950 000) farqli — spec bitta tomonlama komissiyani nazarda tutgan. **Bu Phase 10'ning
scope'idan tashqarida** — `checkout_service.py`ning `total_amount` formulasini o'zgartirish
allaqachon shippinglangan va testlangan Phase 7 checkout'ga ta'sir qilishi mumkin edi, shuning
uchun bu bosqichda teginilmadi. `PaymentService._post_to_ledger()` esa buni **halol modellaydi**:
ikkita alohida `PLATFORM_COMMISSION` ledger yozuvi qo'shadi (`entry_metadata={"leg":
"buyer_service_fee"}` va `{"leg": "product"}`), shunda yangi ledger checkout haqiqatda nima
undirganini aniq aks ettiradi va `ReconciliationService.check_order_balance()` invarianti (§13.5)
har doim to'g'ri balansda qoladi. Bu biznes-qaror sifatida alohida follow-up vazifaga
belgilangan (ataylab ikki-fee dizayn yoki tuzatilishi kerak bo'lgan xato — qaysi biri to'g'ri
ekanini hal qilish kerak).

### 13.3 Wallet: pending → available

| Rol | PENDING'ga kredit | AVAILABLE'ga o'tish | CANCELLED bo'lsa |
|---|---|---|---|
| Farmer | To'lov muvaffaqiyatli bo'lganda (`PaymentService._post_to_ledger`) | Order `COMPLETED` bo'lganda (`OrderStatusService._release_farmer_earning`) | Order `CONFIRMED`/`FARMER_ACCEPTED`dan `CANCELLED`ga o'tsa, pending earning qaytarib olinadi (`_reverse_farmer_pending_earning`) |
| Driver | Delivery `DELIVERED` bo'lganda (`DeliveryService.complete()`) | Order `COMPLETED` bo'lganda (xuddi shu `complete()` chaqiruvi ichida — ikkalasi ham bitta metodda, cross-call holat taxmin qilinmaydi) | — (driver earning faqat `DELIVERED`dan keyin yoziladi, undan oldingi bekor qilish uchun reversal kerak emas) |
| Platform | `PLATFORM_COMMISSION` yozuvlari to'g'ridan-to'g'ri `available_balance`ga kredit qilinadi (pending bosqichi yo'q — platforma o'z komissiyasini kutishga hojat yo'q) | — | — |

Farmer holatida pending→available ikki xil chaqiruv (to'lov vaqti va order-completion vaqti)
o'rtasida bo'lingani uchun, `_release_farmer_earning`/`_reverse_farmer_pending_earning` avval
`_has_pending_farmer_earning()` orqali shu order uchun haqiqatan `FARMER_EARNING` ledger yozuvi
mavjudligini tekshiradi — aks holda to'lovsiz (masalan test fixture orqali `transition()`ni
to'g'ridan-to'g'ri chaqiradigan) order `pending_balance`ni manfiyga tushirib qo'yishi mumkin edi
(DB CHECK constraint buzilishi). Driver holatida bunday guard shart emas — ikkala yarim bitta
metod chaqiruvida, shu sabab holat har doim izchil.

### 13.4 To'lov, webhook va idempotentlik

`PaymentService.pay(order, idempotency_key=None, test_scenario=None)` — avval `idempotency_key`
bo'yicha qidiradi (mavjud bo'lsa, o'sha payment qaytariladi, yangisi yaratilmaydi), so'ng
provider'ga murojaat qiladi va har bir urinishni (muvaffaqiyatli yoki yo'q) `payment_attempts`ga
yozadi. `MockPaymentProvider` uchta nomlangan test-stsenariyni qo'llab-quvvatlaydi:
`TEST_SUCCESS` (default), `TEST_FAILED` (darhol muvaffaqiyatsiz), `TEST_PENDING` (`PROCESSING`
holatida qoladi — webhook orqali keyinroq yakunlanadi).

`POST /payments/webhook/{provider}` — HMAC-SHA256 imzoni (`_verify_signature`, xom body +
timestamp) va `webhook_timestamp_tolerance_seconds`(300s) chegarasini tekshiradi. `payment_
webhooks`ning `unique(provider, event_id)` cheklovi orqali bir xil hodisa qayta yuborilsa (provider
at-least-once yetkazish kafolati), takror ishlov berilmaydi — lekin baribir `200` bilan javob
qaytariladi (`DuplicateWebhookEventError` maxsus `status_code=200`), chunki `4xx`/`5xx` haqiqiy
provider'larni cheksiz qayta urinishga majbur qiladi.

### 13.5 Reconciliation

`ReconciliationService.check_order_balance(order_id)` — invariant #36'ni tekshiradi: to'langan har
bir order uchun `sum(BUYER_PAYMENT) == sum(FARMER_EARNING)+sum(DRIVER_EARNING)+
sum(PLATFORM_COMMISSION)` (0.01 tolerantlik). `reconcile_payment(payment, provider)` esa
provider'dagi haqiqiy holatni (`get_payment_status`) bizning DB holatimiz bilan solishtiradi —
farq topilsa `financial_audit_logs`ga `PAYMENT_RECONCILIATION_ERROR` yoziladi (avtomatik tuzatish
yo'q — bu faqat kuzatuv/ogohlantirish signali, `GET /admin/finance/reconcile/*` orqali qo'lda
ko'riladi).

### 13.6 Refund va Payout

Refund — to'liq yoki qisman, 8 xil sabab bilan (`RefundReason`), buyer so'raydi
(`POST /buyer/orders/{id}/refund-request`, rate-limited), admin tasdiqlaydi/rad etadi. Tasdiqlangan
refund provider orqali qaytariladi va `REFUND` ledger yozuvi qo'shiladi (`PLATFORM → BUYER`); agar
order hali `COMPLETED`/`CANCELLED` bo'lmagan bo'lsa, farmerning mos ravishdagi pending earning'i
proportsional ravishda (`refund.amount / payment.amount`) qaytarib olinadi. Order bekor qilinganda
(`OrderService.cancel_order()`) to'liq avtomatik refund so'raladi
(`RefundService.auto_request_full_refund`, agar to'lov `PAID` holatda bo'lsa).

Payout — farmer/driver o'z `available_balance`idan pul yechib olishni so'raydi
(`MIN_PAYOUT_AMOUNT`dan kam bo'lmasligi kerak). Summasi so'rov paytida darhol yechiladi (invariant
#35) — admin keyinchalik faqat `complete`/`fail` qiladi; `fail` bo'lsa yechilgan summa
`available_balance`ga qaytariladi.

### 13.7 Realtime va bildirishnomalar integratsiyasi

Moliyaviy hodisalar (`PAYMENT_SUCCESS`/`PAYMENT_FAILED`/`EARNING_CREATED`/`REFUND_*`/`PAYOUT_*`)
`EventService.emit_user_event(durable=False)` orqali `user:{id}` kanaliga yuboriladi — bu faqat
realtime "nudge" (durable outbox qatori yaratilmaydi, chunki bu hodisalar allaqachon o'zining
doimiy yozuvi bor: `Payment`/`Refund`/`Payout` jadval qatorlari, qayta yuborish/audit uchun outbox
kerak emas). §12.1'dagi order-event outbox pattern'idan farqli — bu yerda `durable=True` kerak
emasligi ataylab qilingan tanlov.

## 14. Admin Panel, RBAC & Platform Management (Phase 11)

### 14.1 Ikki xil admin autentifikatsiya — nega ikkalasi ham qoldirildi

Phase 4-10'dagi ~10 ta admin router (`admin_farmers.py`, `admin_drivers.py`,
`admin_buyers.py`, moliyaviy routerlar, va h.k.) `require_role(UserRole.
ADMIN)` orqali oddiy `User`/telefon+OTP tizimidan foydalanib kelgan.
Phase 11 buni almashtirmaydi — ustiga qo'shadi: yangi email+parol
`admin_users` tizimi (`docs/database.md` §14.1) `require_permission()`
orqali BARCHA shu eski routerlarga ham ulanadi, lekin eski token turi
("legacy grandfather") hamon to'liq huquq bilan ishlayveradi. Bu qaror
Phase 10'dagi "eski kodni buzmaslik" presedentiga to'g'ridan-to'g'ri mos
keladi — 10 ta allaqachon test qilingan router'ning autentifikatsiya
qatlamini qayta yozish xavfi, granular RBAC'ning foydasidan katta deb
baholandi.

### 14.2 Permission modeli

38 ta permission kodi (`app/core/permissions.py`, masalan
`"farmers.verify"`, `"payments.read"`) 6 ta rolga taqsimlangan:

| Rol | Qamrovi |
|---|---|
| SUPER_ADMIN | Barchasi |
| ADMIN | Barchasi, faqat `admin_users.manage`/`settings.manage`/`feature_flags.manage`dan tashqari |
| MODERATOR | Farmer/driver tasdiqlash, mahsulot moderatsiyasi, kategoriya, support — moliyaga kirish yo'q |
| FINANCE_MANAGER | To'lovlar, refundlar, payoutlar, hisobotlar — driver/farmer tasdiqlashga kirish yo'q |
| LOGISTICS_MANAGER | Driver/vehicle/delivery boshqaruvi — moliya va moderatsiyaga kirish yo'q |
| SUPPORT_MANAGER | Faqat support ticketlar + asosiy foydalanuvchi/order ko'rish |

Bu taqsimot spec §76'ning aniq talablarini qondiradi ("MODERATOR moliyaga
kira olmasin", "FINANCE_MANAGER driver tasdiqlay olmasin") — va sinov shu
haqiqiy seed qilingan grant'lar ustida o'tkaziladi, farazga asoslanmaydi
(`docs/database.md` §14.2).

### 14.3 Mahsulot moderatsiyasi — ikki mustaqil holat

`ProductStatus` (Phase 6, fermer nazorati: DRAFT/ACTIVE/OUT_OF_STOCK/
INACTIVE) va `ProductModerationStatus` (Phase 11, admin nazorati: PENDING/
APPROVED/REJECTED/SUSPENDED) — ikkalasi ham mustaqil, bitta state
machine'ga birlashtirilmagan (Phase 6'ning allaqachon testlangan status
o'tishlariga tegmaslik uchun ataylab). Marketplace'da ko'rinish uchun
IKKALASI ham talab qilinadi — invariant #41.

### 14.4 Driver suspension — yangi mustaqil maydon

Farmer/buyer'dan farqli o'laroq, driver'da avval faqat `verification_
status` bo'lgan (Phase 8) — admin suspend/unsuspend imkoniyati yo'q edi.
Phase 11 `DriverProfile.admin_status` (ACTIVE/SUSPENDED) qo'shadi —
`DriverStatus` operatsion state machine'iga (OFFLINE/AVAILABLE/BUSY/
ON_DELIVERY, matching/offer logikasi to'g'ridan-to'g'ri shunga bog'liq)
tegmasdan, farmer/buyer suspend naqshini takrorlaydi.

### 14.5 Driver reassignment oqimi

Admin bitta delivery'ni boshqa haydovchiga qayta tayinlashi mumkin (spec
§24): joriy tayinlov bekor qilinadi (`cancelled_at`, barcha SENT
takliflar CANCELLED), yangi haydovchi TO'G'RIDAN-TO'G'RI tayinlanadi
(offer/accept aylanmasisiz — bu admin majburlash, oddiy dispatch emas).
Order status state machine'da orqaga qaytish yo'q edi (faqat oldinga) —
shu sabab reassignment avval `DRIVER_SEARCHING`ga qaytaradi (agar hali u
yerda bo'lmasa), so'ng `DRIVER_ASSIGNED`ga o'tkazadi — invariant #45,
driver o'zi bekor qilgan holatidagi (Phase 8 spec §51) bilan bir xil ikki
bosqichli mexanizm.

### 14.6 Tizim monitoring va fon vazifalar kuzatuvi

`BackgroundJob` — har bir Celery task ishga tushishi haqidagi umumiy
yozuv (`@track_job` dekoratori orqali, alohida DB sessiyada, task'ning
o'zi ishlatgan sessiyadan mustaqil) — bu Phase 9'ning `outbox_events`'idan
(bitta HODISA yetkazilishi haqida) farqli, bitta JOB ISHGA TUSHISHI
haqida (spec §42 vs §43'ning aniq ajratishi). `GET /admin/system` uch xil
komponentni jonli tekshiradi (DB `SELECT 1`, Redis `PING`, Celery
`inspect().stats()`, storage backend) — har biri mustaqil, birortasi
ishlamasa butun endpoint emas, faqat o'sha komponent "down" deb
belgilanadi.

### 14.7 Export arxitekturasi

CSV/XLSX export har doim fon vazifasi orqali (`jobs.report_export`,
sinxron emas) — spec §60'ning "katta export fon vazifasi orqali"
talabini soddalashtirib, HAR BIR export'ni (hajmidan qat'iy nazar) bir xil
yo'l orqali o'tkazadi, "katta"ni alohida aniqlash shart emas. Tayyor
bo'lgach so'ragan foydalanuvchiga `SYSTEM_ALERT` bildirishnoma boradi.

## 15. Marketplace, search, cart & checkout engine (Phase 12)

Phase 6/7 allaqachon marketplace (qidiruv, filtr, saralash), savat
(ko'p-fermerli, narx-snapshot) va checkout'ning (order-group + fermer
bo'yicha splitting, idempotency, row-lock orqali stock kamayishi) katta
qismini production-darajasida qurgan edi. Bu bosqich haqiqatan yetishmayotgan
narsalarni qo'shadi — stock reservation, mahsulot review'lari, stock alert,
qidiruv tarixi/tavsiyalari, olib ketish kodi, va bitta buyer amali bilan
ko'p-fermerli guruhni to'lash — mavjud arxitekturani qayta yozmasdan.

### 15.1 Stock reservation — yangi jadval, eski xatti-harakat ustiga

`available_quantity` checkout paytida darhol kamayadi, xuddi Phase 7'dagidek
— bu o'zgarmagan. Yangi narsa: har bir order item uchun `StockReservation`
qatori (`RESERVED` → `SOLD` to'lovdan keyin, yoki `RELEASED` bekor
qilinganda/muddat o'tganda). `jobs.stock_reservation_release` (har 2
daqiqada) muddati o'tgan, hali to'lanmagan bandlarni topib, miqdorni
qaytaradi — order statusining o'ziga tegmaydi (invariant #46).

### 15.2 Mahsulot review'lari — `Rating`dan mustaqil

`product_reviews` — mahsulotning o'zi haqida, `order_item_id` orqali (bitta
xarid — bitta review). `ratings` (Phase 8) esa odam haqida (fermer/driver),
order orqali. Ikkalasi bir-biriga bog'liq emas va ikkalasini ham qoldirish
mumkin — ular boshqa-boshqa narsani o'lchaydi.

### 15.3 "Bitta umumiy to'lov" — UX qatlamida, moliyaviy modelda emas

Ko'p-fermerli OrderGroup uchun `PaymentService.pay_group()` har bir
to'lanmagan orderni birma-bir to'laydi, lekin buyerga bitta tugma/bitta
so'rov sifatida ko'rinadi. Har bir order hali ham o'z alohida `Payment`
qatoriga, o'z ledger yozuvlariga ega — Phase 10'ning double-entry
kafolatlariga tegilmagan (invariant #51).

### 15.4 `checkout_sessions` nega yo'q

Spec `checkout_sessions` jadvalini va `/checkout` → `/checkout/{id}` →
`/checkout/{id}/confirm` API shaklini so'raydi. Bu loyihada `OrderGroup`
`PENDING` holatida turgani — checkout allaqachon "session" — va to'lash
("confirm") allaqachon mavjud, alohida qadam. Shu sabab alohida jadval
qo'shilmadi; `/checkout/*` endpoint'lari faqat mavjud
`CheckoutService`/`PaymentService` metodlarining nomlash-mos alias'lari
(invariant #52, `docs/database.md` §15.1'da to'liq asoslash).

### 15.5 Qidiruv: yangi indeks yo'q, yangi ranking bor

`ProductRepository.search()` allaqachon Phase 6'dan beri `tsvector` +
PostGIS masofa + faceted filtrlarga ega edi. Bu bosqich qo'shgani: aniq
nom mosligi → nom bilan boshlanish → nom ichida bor → kategoriya mosligi →
tavsif (ts_rank) tartibidagi relevance ranking (faqat `q` berilgan va
saralash sukut bo'yicha bo'lganda), `farmer_id` filtri, va oddiy prefix-
asosli autocomplete (`suggest()`) — Elasticsearch yoki alohida indeks
qo'shilmagan (spec §82 buni talab qilmaydi).

## 16. Driver marketplace & smart dispatch engine (Phase 13)

Phase 13 spec'ining katta qismi Phase 8 (dispatch, offer, accept race-guard,
ranking, radius kengayishi) va Phase 9-11 (realtime, SLA, admin reassignment)
allaqachon qurgan narsalarning qayta tavsifi edi — kod yozishdan oldin
o'tkazilgan tekshiruv (Phase 12'dagi kabi usul, §15) buni tasdiqladi. To'liq
texnik tafsilotlar `docs/database.md` §16'da; bu yerda faqat biznes-qoida
darajasidagi qaror va sabablar.

**Qayta qurilmagan narsalar (ataylab):** `DriverStatus` 5 holatli modelga
kengaytirilmadi — ONLINE, mavjud `AVAILABLE`ning o'zi (§16.1, invariant #53
yangi vehicle-tekshiruvi bilan). Offer batching/radius kengayish mexanizmi
allaqachon spec talab qilgan naqshni bajaryapti — qayta yozilmadi (database.md
§16.3). Redis GEO'ga o'tish hali ham kechiktirilgan — PostGIS hozirgi
hajmda yetarli.

**Yangi qo'shilgan narsalar:** reject-cooldown (invariant #54), haydovchi
daromadining oldindan ko'rinishi (invariant #55), qidiruv muvaffaqiyatsiz
bo'lgandagi `FAILED` holati + qayta urinish/bekor qilish yo'llari
(invariant #56-57), ishlaydigan shikoyat tizimi — avval faqat modellar
mavjud edi, xizmat qatlami umuman yo'q edi (invariant #58), va delivery
chat (invariant #59, §12.6'da yangilangan).

**Qasddan qilinmagan narsalar:** masking/proxy qo'ng'iroq arxitekturasi
(spec o'zi "MVP: oddiy contact action" deb belgilagan, va ochib beriladigan
kontakt amali hali umuman yo'q); driver trust-score/jarima tizimi (spec
"optional, dispatch rankingda" deb belgilagan — `driver_ranking_weight_
fairness`ning standart 0 og'irligi bu yo'nalishdagi yagona tayyor
qurilma, to'liq trust-score esa spec aniq qoidalarini bermagan).

## 17. Communication, chat, notifications & support tizimi (Phase 14)

Phase 14 spec'i to'rtta suhbat turini (BUYER_FARMER/BUYER_DRIVER/FARMER_DRIVER/
SUPPORT) bitta umumiy tushunchaning ko'rinishlari sifatida tasvirlaydi. Ikkitasi
— BUYER_DRIVER va SUPPORT — allaqachon ikkita mustaqil, tor jadval orqali
mavjud edi (`delivery_messages`, Phase 13; `support_ticket_messages`, Phase 11).
Shu ikkalasini saqlab, yana ikkita yangi tur uchun uchinchi parallel chat
tizimi qo'shish o'rniga, bu faza barchasini bitta `conversations`/
`conversation_participants`/`messages` tizimiga birlashtirdi — texnik
tafsilotlar `docs/database.md` §17'da; bu yerda faqat biznes-qoida darajasidagi
qaror va sabablar.

**Konsolidatsiya qarori:** spec'ning o'zi to'rtta turni bitta ro'yxatda
tasvirlashi ikkita mustaqil, ma'no jihatdan bir xil chat jadvalini "production-
ready" arxitektura sifatida asoslab bo'lmasligini ko'rsatdi (invariant #60,
§12.6). Bitta amaliy natija: `DeliveryChat.tsx` frontend komponenti endi barcha
uchta buyurtma-bog'liq suhbat turi uchun qayta ishlatiladi, admin support UI'i
esa boshqa har qanday suhbat kabi bir xil `messages` qatorlarini ko'rsatadi.

**Qo'shimcha jadval qo'shilmagan joylar (ataylab):** o'qilganlik holati uchun
alohida `message_read_status` jadvali yo'q — har bir suhbatda ≤2 faol
ishtirokchi bo'lgani uchun `last_read_at`ning o'zi yetarli (invariant #63).
Presence (online holat) va typing indikatorlari Postgres'ga umuman yozilmaydi —
faqat Redis (TTL bilan) va WebSocket orqali, chunki ikkalasi ham tabiatan vaqtinchalik
(`docs/database.md` §17.8). E'lonlar (`announcements`) uchun alohida "yuborilgan"
kuzatuv jadvali yo'q — `sent_at IS NULL` shartining o'zi idempotent sweep'ni
ta'minlaydi (`docs/database.md` §17.9).

**Ikki qatlamli bildirishnoma sozlamalari:** mavjud global `NotificationPreference`
(Phase 9) o'zgarishsiz qoldi; ustiga `NotificationTypePreference` (turga xos,
har bir kanal uchun nullable override) qo'shildi. Kritik to'rt tur hech qachon
o'chirilmaydi (invariant #64). Shablonlar (`notification_templates`) esa faqat
yangi 4 tur uchun, faqat o'zbek tilida urug'lantirildi — Phase 8-13'dagi ~30 ta
mavjud, qattiq kodlangan bildirishnoma joyini qayta yozish bu fazaning maqsadi
emas edi, ataylab qilinmadi (`docs/database.md` §17.4).

**OTP va parolni tiklash — spec bilan arxitektura o'rtasidagi nomuvofiqlik
ochiq hal qilindi:** OTP endi `use_case` bo'yicha nomlanadi, shunda bir xil
telefon uchun ikkita mustaqil oqim to'qnashmaydi (invariant #65). Spec'ning
umumiy parolni tiklash oqimi oddiy `User`lar uchun arxitektura jihatidan
qo'llanilmaydi (ular hech qachon parolga ega bo'lmagan, faqat telefon+OTP) —
buni majburan qo'shish yoki spec bo'limini e'tiborsiz qoldirish o'rniga, faqat
`AdminUser` uchun qurildi, nomuvofiqlik hujjatlashtirildi (invariant #66).

**Support + chat integratsiyasi:** support ticket'lar endi o'z `Conversation`
qatoriga ega, xabar almashish umumiy `messages` orqali boradi, lekin ichki
eslatmalar (`support_ticket_notes`) strukturaviy jihatdan butunlay alohida
saqlanadi — bu foydalanuvchiga hech qachon oshkor bo'lmasligi kelajakdagi so'rov
xatosidan mustaqil kafolatlangan (invariant #67). SLA muddati va eskalatsiya
mexanikasi — invariant #68. Haydovchi/admin qayta tayinlanganda ishtirokchi
almashtirish (participant-swap) — invariant #69, Phase 13'da haydovchi uchun
o'rnatilgan naqshning umumlashtirilgani.

**Qasddan qilinmagan yoki qisman qoldirilgan narsalar:** email/SMS provayderlari
spec'ning o'zi belgilagan "MVP: mock" ko'rsatmasiga muvofiq hali ham mock
holicha qoldi — haqiqiy Twilio/SendGrid integratsiyasi keyingi fazaga
qoldirilgan; yuk sinovi (100k foydalanuvchi/10k WebSocket ulanish) uchun
haqiqiy infratuzilma bu muhitda mavjud emas, shuning uchun faqat
kuzatuvchanlik (observability) va arxitektura ilgaklari (hooks) qurilgan,
haqiqiy yuk ostida sinov o'tkazilmagan.

## 18. Analytics, BI & Business Intelligence (Phase 15)

MVP arxitekturasi — oddiy PostgreSQL agregatsiya (spec §1 ClickHouse/
BigQuery/Snowflake'ni keyingi bosqichga qoldiradi). To'liq texnik
asoslash `docs/database.md` §18'da; bu yerda faqat biznes-qoida
darajasidagi qaror va sabablar.

**Yagona haqiqat manbai muammosi hal qilindi, birlashtirish orqali emas,
kuzatuv orqali:** Phase 15'dan oldin GMV/revenue kamida uchta mustaqil
usulda hisoblangan edi (`AnalyticsService.sales()` — order-asoslangan,
`FinanceDashboardService` va `ReportService.financial_report()` — ikkalasi
ham ledger-asoslangan, lekin turli formulalar bilan), hech qanday
kelishuv tekshiruvisiz. Bu fazada ularning birortasi ham o'chirilmadi
yoki birlashtirilmadi (Phase 10/11 kodiga tegishga hojat yo'q, xavfli
bo'lardi) — o'rniga to'rtinchi, ledger-asoslangan hisoblash qo'shildi,
maxsus shu ikkalasini **kuzatish** uchun, va kelishmasa CRITICAL alert
chiqaradi (invariant #73, §18.3).

**Haydovchi sessiyalari — haqiqiy bo'shliq yopildi:** bu fazadan oldin
`DriverService.set_status()` faqat `DriverProfile.status`ni almashtirar
edi, hech qanday davomiylik yozuvi yaratilmasdi. Endi har bir AVAILABLE↔
OFFLINE o'tishda `DriverSession` ochiladi/yopiladi (invariant #72),
bu haqiqiy "onlayn soatlar" va foydalanish (utilization) formulasini
beradi — Phase 11'dagi taxminiy oyna-asoslangan usul o'zgarishsiz qoladi
(admin dashboard uchun taxmin, haydovchining o'z kunlik ko'rsatkichi
uchun emas).

**Hudud aniqlash — real geokodlash emas, pragmatik matn moslashtirish:**
Uzbekistan hududlari uchun poligon chegara ma'lumotlari yo'q va
qurilmadi — `RegionResolver` manzilning `city`/`district` matnini
`Region.name`/`aliases` bilan solishtiradi (invariant #74). Bu cheklovni
oshkor qiladi (moslik topilmasa `region_id` `NULL` qoladi, "Noma'lum"
seed-hudud faqat agregatsiya vaqtida ishlatiladi) — soxta aniqlikni
da'vo qilish o'rniga.

**Bekor qilish va to'lov muvaffaqiyatsizligi tasnifi — hisoblanadi,
saqlanmaydi:** ikkalasi ham mavjud, aniqroq ustunlar (`CancellationReason`,
`DriverCancellationReason`, `PaymentAttempt.error_code`) ustida
hisobot vaqtida hisoblanadigan sof funksiyalar, uchinchi ortiqcha ustun
qo'shilmadi (invariant #75) — bu loyihaning "hisoblab bo'ladigan narsaga
ortiqcha ustun qo'shma" prinsipiga mos keladi (masalan, suhbat yozish
huquqi, xabar holati kabi).

**Katta eksportlar — oqim sifatida, xotira muammosisiz:** CSV/XLSX
eksport generatorlar orqali sahifalab yoziladi, PDF esa xulosaviy hujjat
(1000 qatorgacha) — 100,000+ qatorli eksport xotira ishlatilishini
oshirmaydi (invariant #76, kritik test §106). Rejalashtirilgan
hisobotlar (`ScheduledReport`) Phase 14'ning `Announcement.send_due()`
naqshini takrorlaydi — muddati kelgan hisobot avtomatik yaratiladi va
navbatga qo'yiladi, xuddi admin qo'lda so'ragandek (invariant #77).

**Vaqt zonasi — yangi agregatsiya uchun Toshkent-mahalliy, eski kod
o'zgarishsiz:** yangi kunlik/soatlik ishlar Toshkent mahalliy kun/soat
chegaralaridan foydalanadi (invariant #78, kritik test §105) — lekin
Phase 11'ning `daily_analytics` workeri va haydovchi daromadining eski
`earnings()`/`today_earnings()` metodlari o'zining UTC-kun konvensiyasida
qoladi, ataylab o'zgartirilmagan (mavjud, ishlaydigan kodga tegishning
hojati yo'q edi). Haydovchi daromadining davr bo'yicha yangi
ko'rinishi (`earnings_by_period()`) esa ledgerdan hisoblanadi, eski
`transactions` jadvalidan emas (invariant #79, kritik test §103).

**Qasddan qilinmagan yoki qisman qoldirilgan narsalar:** email/SMS
provayderlari hali ham mock (spec'ning o'zi "MVP: mock" deb belgilagan);
Redis keshlash (spec §82-84) bu fazada qurilmadi — har bir admin
analytics endpoint hamon har safar to'g'ridan-to'g'ri Postgres'ga
so'rov yuboradi; bu fazada qo'shilgan jadval/indekslar kelajakdagi kesh
qatlami oldida turadigan narsa, lekin keshning o'zi (va uning har bir
order/to'lov/yetkazish yakunlanish nuqtasiga invalidatsiya ilgaklari)
alohida, past ustuvorlikdagi ish deb baholandi — jim qoldirilmasdan,
ochiq belgilandi. Yuk sinovi (100k foydalanuvchi/10k WebSocket ulanish)
haqiqiy infratuzilma yo'qligi sababli o'tkazilmadi — faqat kuzatuvchanlik
va arxitektura ilgaklari qurildi.

## 19. Smart Dispatch & Dynamic Pricing Engine (Phase 16)

To'liq texnik asoslash `docs/database.md` §19'da; bu yerda faqat
biznes-qoida darajasidagi qaror va sabablar.

**OFFER_SENT — qo'shimcha holat, o'zgartirish emas, lekin butun kodni
tekshirishni talab qildi (invariant #80):** `DeliveryRequestStatus`ga
yangi `OFFER_SENT` qo'shildi ("offer chiqdi, javob kutilmoqda"),
spec'ning `REQUESTED`/`SEARCHING_DRIVER` kabi boshqa nomlari esa ataylab
qo'shilmadi (mavjud qiymatning sinonimi yoki hech qanday ishlab
chiqaruvchi kod yo'q). Bu o'zgarish butun kodda `status == SEARCHING`
tekshiruvlarini birma-bir ko'rib chiqishni talab qildi — eng muhimi,
`DriverOfferService.accept()`ning race-condition himoyasi, aks holda
har qanday accept "allaqachon tayinlangan" xatosiga uchragan bo'lardi.

**Narx muzlatish — "hech qachon tayinlangan", "hozir tayinlangan" emas
(invariant #81):** narx driver birinchi marta qabul qilgan zahoti
qulflanadi va keyinchalik bekor qilinsa/qayta tayinlansa ham ochilmaydi
— `DriverAssignmentRepository.has_ever_been_assigned()` shu semantikani
ta'minlaydi. Bu spec'ning "narx driver qabul qilgandan keyin
o'zgarmasligi kerak" talabini eng oddiy, xatoga chidamli tarzda
bajaradi.

**Dinamik narxlash — yangi parallel servis emas, mavjud formulaning
kengaytmasi (invariant #82):** `DeliveryFeeService` bitta joyda qoladi,
ichida ikkita yo'l bilan (`_calculate_legacy`/`_calculate_dynamic`) —
Phase 15'ning "bir nechta mustaqil GMV formulasi — noto'g'ri naqsh"
xulosasi shu yerda ham qo'llanildi. `PricingRule`/`SurgeRule` jadvallari
bo'sh boshlanadi (admin to'ldiradi) — misol sifatida o'ylab topilgan
"namuna qoida" qo'shilmadi, chunki bo'sh jadval "hech narsa mos
kelmadi → eski chiziqli formula" yo'lini haqiqiy MVP xatti-harakati
sifatida sinaydi.

**Talab qilinadigan transport turi — haqiqiy oldingi bo'shliq yopildi
(invariant #83):** checkout hech qachon `vehicle_type_required`ni
o'rnatmagan edi (doim NULL) — `determine_required_vehicle_type()`
(sof, konfiguratsiya-asoslangan funksiya) endi checkout vaqtida
chaqiriladi va ham saqlanadigan ustunga, ham narx hisoblashga
uzatiladi. Bu ataylab qilingan xatti-harakat o'zgarishi: ko'pgina
buyurtmalar endi platforma tarixida birinchi marta haqiqiy transport
ustama to'lovini oladi.

**Haydovchi to'lovi — surge ulushi alohida foizda (invariant #84):**
`driver_payout_split_detailed()` narxning surge/demand qismini o'z
`driver_surge_share_percentage`si bilan, qolganini esa oddiy
`driver_payout_percentage` bilan ajratadi — offer kartochkasidagi
oldindan ko'rinadigan daromad esa hamon oddiy tekis foiz bilan
hisoblanadi (surge ulushini oldindan ko'rsatish qiymatga arzimaydi deb
topildi).

**Haydovchi sifat balli — hisoblanadi, saqlanmaydi (invariant #85):**
`DriverQualityService` (rating 30% / completion 25% / acceptance 15% /
cancellation 15% / on-time 15%) o'qish vaqtida hisoblanadi — Phase 15'ning
"hisoblab bo'ladigan narsaga ustun qo'shma" prinsipi shu yerda ham
davom etadi. Tarixi yo'q haydovchi har bir tarkibiy qismda "signal yo'q"
holatida mukammal ball oladi, jarima olmaydi.

**Haydovchi bekor qilish jarimasi — haqiqiy oldingi bo'shliq yopildi
(invariant #86):** offer rad etishning cooldown'i bor edi, lekin qabul
qilgandan keyin bekor qilishning hech qanday oqibati yo'q edi. Endi
xuddi shu `DriverCooldown` mexanizmi qayta ishlatiladi
(`reason="REPEATED_CANCELLATION"`), belgilangan oynada belgilangan
sondan ko'p bekor qilinsa ishga tushadi.

**GPS anomaliya aniqlash — sun'iy intellekt shart emas (invariant
#87):** uchta arzon evristika (imkonsiz tezlik, joylashuv sakrashi,
soxta harakatsizlik) — hech qanday ML modeli yo'q, spec'ning o'zi buni
talab qilmagan ("AI shart emas"). Faqat admin ko'rinishi uchun
belgilanadi, lokatsiya yozuvining o'zini hech qachon bloklamaydi.

**Ataylab ochiq qoldirilgan narsalar:** parallel-offer dispatch (flag
mavjud, `PARALLEL_OFFERS` default o'chiq — ketma-ket dispatch hamon
yagona amalga oshirilgan usul); buyer-cancellation-fee (haydovchi
allaqachon yo'lda bo'lsa, spec §78) — kim to'lov oladi, qaytarish bilan
qanday bog'lanadi kabi moliyaviy siyosat savollari bu fazaning yagona
qarori bo'lishi kerak emas deb topildi, shuning uchun hujjatlashtirilgan
maqsad sifatida qoldirildi, taxmin qilinmadi; real routing provider
(`RoutingProvider` interfeysi va Redis keshi tayyor, lekin
`SimpleRoutingProvider` haversine hamon yagona amalga oshirilgan usul);
va 100 ta bir vaqtdagi driver-accept yuk sinovi — haqiqiy infratuzilma
yo'qligi sababli o'tkazilmadi, faqat ketma-ket yarim invariant
(`tests/test_phase16_dispatch_db.py`) tekshirildi.

## 20. Marketplace, Product Discovery & B2B Ordering Engine (Phase 17)

To'liq texnik asoslash `docs/database.md` §20'da; bu yerda faqat
biznes-qoida darajasidagi qaror va sabablar. Explore-agent surveyi
(28 ta yo'nalish) ko'rsatdiki, marketplace yadrosi — mahsulotlar,
kategoriyalar, qidiruv, ko'p-fermerlik savat, fermer bo'yicha bo'linadigan
checkout, zaxira rezervatsiyasi, buyurtma-band narx snapshoti — Phase
6/7/12'da allaqachon to'liq qurilgan; bu faza faqat haqiqiy bo'shliqlarni
yopadi.

**Wholesale narx — bitta formula, checkout va savat hech qachon
kelishmovchilikka tushmasin (invariant #87):** `calculate_unit_price()`
yagona haqiqat manbai — savat har bir miqdor o'zgarishida uni chaqiradi
(shuning uchun `price_snapshot` doim joriy miqdor uchun to'g'ri tier
narxini aks ettiradi), checkout esa `Product.price`ni to'g'ridan-to'g'ri
o'qish o'rniga xuddi shu funksiyani order yaratish vaqtida qayta
chaqiradi. Ikkita alohida narx hisoblash yo'li hech qachon paydo
bo'lmaydi.

**SKU — kirill nomlar uchun ham ma'noli, "XXX" emas (invariant #88):**
Backend SKU generatsiyasi avval kirill matnni lotinga o'giradi
(`uzbek_transliteration.py`, qidiruv normalizatsiyasi bilan bir xil
modul), so'ng ASCII-fold qiladi — sof `unicodedata` NFKD fold kirillni
butunlay tashlab yuboradi (lotin harflaridagi kabi ASCII-ga yaqinlashuvchi
dekompozitsiyasi yo'q), bu esa har bir kirill nomli mahsulot uchun
"XXX" kodini ishlab chiqargan bo'lardi. Bu xato pytest orqali ishlab
chiqarishdan oldin ushlandi va tuzatildi.

**Qidiruv normalizatsiyasi — bitta so'rov, ikkita skript (invariant
#89):** "pomidor" va "помидор" bir xil mahsulotni topishi kerak (spec
§21). `ProductRepository.search()`/`suggest()` so'rovni ikkala shaklda
ham (yozilganidek va o'zaro-skript transliteratsiyasi bilan) sinaydi,
OR orqali birlashtirilgan — `tsvector('simple', ...)` moslashuvi
o'z-o'zidan bunga qodir emas, chunki 'simple' konfiguratsiyasi hech
qanday skript normalizatsiyasi qilmaydi.

**Zaxira ko'rsatish — aniq son emas, faqat holat (invariant #90):**
`stock_display_for()` IN_STOCK/LOW_STOCK/OUT_OF_STOCK hisoblaydi,
aniq `available_quantity` sonini hech qachon oshkor qilmaydi — bu
raqobatchilar uchun strategik ma'lumot bo'lishi mumkin (spec §58-59).

**Narx tarixi va zaxira jurnali — audit, ikkinchi haqiqat manbai emas
(invariant #91):** `ProductPriceHistory` va `InventoryTransaction`
mavjud tirik ustunlar (`Product.price`/`available_quantity`) yonida
qo'shimcha "nega o'zgardi" jurnali — hech qachon o'zi hisoblash manbai
sifatida ishlatilmaydi.

**RFQ/Quote — mahsulot allaqachon bitta fermerga tegishli, shuning
uchun alohida farmer_id maydoni kerak emas (invariant #92):** `Rfq`
`product_id` bilan bog'langan (spec'ning o'zi kabi) — `Product` doim
aynan bitta fermerga tegishli bo'lgani uchun, RFQ o'sha bitta fermerga
so'rov bo'lib qoladi. `RfqService.accept_quote()` `CheckoutService`ning
xususiy manzil-hal qilish va guruh-raqamlash yordamchilarini qayta
ishlatadi (kompozitsiya, dublikatsiya emas) — checkout va RFQ orqali
yaratilgan buyurtmalar hech qachon ikki xil shaklga ega bo'lmaydi.

**Recurring order — faqat arxitektura, ishlaydigan avtomatik buyurtma
emas (invariant #93):** to'liq CRUD mavjud, lekin `next_run_at`ni
o'qib haqiqiy buyurtma yaratadigan hech qanday scheduler ulanmagan —
spec'ning o'zi "MVP: arxitektura tayyor" deb ataylab belgilagan.

**Invoice — har bir Order uchun, checkout paytida avtomatik (invariant
#94):** `OrderGroup` emas, balki `Order` (fermer-bo'yicha sub-buyurtma)
bilan 1:1 — checkout va RFQ-qabul ikkalasi ham order yaratilgan zahoti
invoice yaratadi, alohida trigger yoki keyingi ish kerak emas. Qator
elementlari `order.items`dan render vaqtida o'qiladi, invoice'da
dublikat qilinmaydi.

**Bulk import — bitta yomon qator butun faylni to'xtatmaydi (invariant
#95):** har bir to'g'ri qator xuddi bitta qo'lda yaratish so'rovi
ishlatadigan `ProductService.create()` orqali o'tadi — SKU generatsiyasi,
origin_region defaulti va status hal qilish ikkala kirish nuqtasida
hech qachon farqlanmaydi. Duplikat aniqlash (spec §65) yumshoq — xato
sifatida belgilanadi, jimgina ikki marta yaratilmaydi.

**Redis kesh — narx/zaxira/status o'zgarsa, darhol bekor qilinadi
(invariant #96):** kategoriyalar, mahsulot tafsiloti, qidiruv takliflari,
"mashhur mahsulotlar" keshlanadi (spec §138-139); `search()`ning o'zi
ataylab keshlanmaydi — filtr/saralash/sahifa kombinatsiyalari juda
ko'p turlicha bo'lgani uchun foydali kesh kaliti bo'la olmaydi.

**Ataylab ochiq qoldirilgan yoki qoldirilgan narsalar:** cursor
pagination (spec §113) qabul qilinmadi — mavjud barcha marketplace
ro'yxat endpointlari allaqachon offset pagination ishlatadi, faqat
yangi endpointlarni almashtirish API pagination shartnomasini
bo'laklab yuborardi; bu ataylab qilingan izchillik qarori, e'tibordan
chetda qolish emas. Haqiqiy recurring-order scheduleri, RFQ/Quote
muddati tugash tozalash ishi va literal ko'lamdagi
concurrency/performance sinovlari (qidiruv <300ms, checkout <500ms,
bitta mahsulotga 100 bir vaqtdagi checkout) haqiqiy Postgres/Redis
infratuzilmasi yo'qligi sababli bajarilmadi — faqat ketma-ket yarim
kritik stsenariylar (`tests/test_phase17_marketplace_db.py`) tekshirildi;
haqiqiy concurrent-oshib ketishdan himoya `ProductRepository.
lock_for_checkout()`ning mavjud `SELECT ... FOR UPDATE` mexanizmiga
tayanadi, Phase 7/12'dan o'zgarishsiz.

## 21. Payment, Wallet, Escrow & Financial System (Phase 18)

To'liq texnik asoslash `docs/database.md` §21'da; bu yerda faqat
biznes-qoida darajasidagi qaror va sabablar. Explore-agent surveyi
ko'rsatdiki, pul harakati yadrosi — Payment/Wallet/ledger/Payout/Refund/
reconciliation/finance dashboard — Phase 7/10'da allaqachon to'liq
qurilgan; bu faza faqat haqiqiy bo'shliqlarni yopadi: escrow (ushlab
turish-keyin-chiqarish), dispute (nizo) va ixtiyoriy komissiya qoidasi.

**Escrow — farmerning ulushi darhol emas, standart holatda esa hech
narsa o'zgarmaydi (invariant #97):** `escrow_release_delay_hours`
standart qiymati **0** — bu aynan Phase-18'gacha bo'lgan "checkout
tugashi bilanoq pending→available" xatti-harakatini saqlab qoladi.
Faqat admin ushbu sozlamani musbat qiymatga o'zgartirsagina, haqiqiy
ushlab-turish mexanizmi ishga tushadi (`jobs.escrow_release` uni
kuzatib boradi). Haydovchi yetkazib berish haqi escrow'ga kiritilmagan
— mavjud, allaqachon to'g'ri ishlayotgan `delivery_service.py`
yo'lini ikkinchi marta xavf ostiga qo'yish bu faza uchun ortiqcha
xavf, deb ataylab qoldirilgan (model docstring'ida asoslangan).

**Nizo escrow chiqarilishini muzlatadi, lekin admin uni yechishi
mumkin (invariant #98):** `DisputeService.open()` escrow holatini
DISPUTED'ga o'tkazadi — oddiy checkout-tugashi orqali chiqarish yo'li
(`start_release`) endi hech narsa qilmaydi. Faqat admin'ning aniq
`RELEASE_FUNDS` qarori (`EscrowService.release_now()`) DISPUTED
holatidan chiqarishga ruxsat beradi — bu ataylab: nizoni farmer
foydasiga hal qilish aynan shu harakat.

**Nizo hal qilish haqiqiy Refund oqimini ishlatadi, qayta yozilmaydi
(invariant #99):** `FULL_REFUND`/`PARTIAL_REFUND` qarorlari mavjud
`RefundService.request_refund()` + `admin_approve()`ni chaqiradi —
provider bilan qaytarish va wallet clawback mantiqi ikki marta
yozilmaydi. `RefundService._process()` endi har qanday muvaffaqiyatli
refund uchun (nizodan kelib chiqqan bo'lsa ham, bo'lmasa ham)
`EscrowService.mark_refunded()`ni chaqiradi — escrow holati har doim
haqiqatga mos keladi. Provider darajasida refund muvaffaqiyatsiz
bo'lsa, nizo OPEN holatida qoladi (xato qaytariladi), soxta "hal
qilindi" belgisi qo'yilmaydi.

**Commission rate snapshot — yozish yetarli emas, o'qish tomoni ham
tuzatildi (invariant #100):** `Payment.commission_rate_snapshot` (spec
§42) to'lov vaqtida qo'llangan stavkani muzlatadi, lekin bu faqat
yarim yechim bo'lardi — checkout'dan keyin farmer to'lovini qayta
hisoblaydigan har bir joy (buyurtma tugashi, bekor qilish
qaytarilishi, escrow chiqarishi, refund clawback) endi ushbu
muzlatilgan stavkani o'qiydi (`CommissionService.
snapshot_or_default()`), yangi standart stavka yoki CommissionRule
o'zgarishi bilan emas. Aks holda, to'lov va buyurtma tugashi orasida
stavka o'zgarsa, ledger'dagi komissiya yozuvi va farmerga to'langan
summa jimgina bir-biriga mos kelmay qolardi.

**Komissiya qoidasi — ixtiyoriy override, standart stavkaga tushish
(invariant #101):** `CommissionRule` (spec §38) Phase 16'ning
`PricingRule`/Phase 17'ning `ProductPriceTier`si bilan bir xil shakl —
bo'sh jadval bilan boshlanadi, mos qoida topilmasa mavjud flat
`platform_commission_rate` sozlamasiga tushadi. Faqat `percentage`
qo'llaniladi — `fixed_amount`/`min_amount`/`max_amount` modelda bor,
lekin hali qo'llanilmaydi (ataylab, yumaloqlash bilan aralashib
ketmasligi uchun).

**Payout — "Withdrawal" qayta nomlanmadi, kengaytirildi (invariant
#102):** spec'ning "Withdrawal" tushunchasi Phase 10'ning `Payout`
modeli — nom o'zgartirilmadi (model/service/API/frontend/testlar
bo'ylab keng ta'sir doirasi uchun asossiz xavf), o'rniga qo'shimcha
ustunlar (`method`, `retry_count`) va `/api/v1/withdrawals` (spec'ning
so'zma-so'z yo'l nomi) — xuddi shu `PayoutService` ustidan yupqa,
rol-bexabar wrapper sifatida qo'shildi.

**Ataylab qurilmagan: to'lov usuli yoqish/o'chirish (invariant
#103):** avval tekshirildi va haqiqatan ham dekorativ ekanligi
tasdiqlandi — `PaymentService.pay()` `PaymentMethod.MOCK`ni shartsiz
qat'iy belgilaydi, buyer tomonidan hech qanday usul tanlash imkoniyati
yo'q. Admin toggle qo'shish hech kim o'qimaydigan konfiguratsiya
bo'lardi — bu loyihaning "kerak bo'lmagan narsa uchun konfiguratsiya
qo'shmaslik" tamoyiliga zid, shuning uchun haqiqiy usul-tanlash oqimi
paydo bo'lguncha ataylab qoldirilgan.

**Ataylab ochiq qoldirilgan yoki qoldirilgan narsalar:** Integer minor
units (spec §5) — mavjud `Decimal`+`Numeric(12,2)` konvensiyasi
o'zgartirilmadi, o'nlab jadvallarni ko'chirish xavfi bu faza doirasiga
nomutanosib. `Money` value-type dataclass qurilmadi — mavjud
`round_money()` konvensiyasi allaqachon xavfsizlikni ta'minlaydi.
Admin/farmer/buyer moliya frontend'i (nizo ko'rib chiqish, komissiya
qoidasi CRUD, escrow ko'rinishi) qurilmadi — Phase 10'ning o'zi uchun
ham hali admin frontend yo'q, har bir oldingi faza kabi ataylab
frontend'siz qoldirilgan. Literal ko'lamdagi concurrency/xavfsizlik
sinovlari (spec §117-126: double-payment/refund/payout poyga
holatlari) `tests/test_phase18_financial_db.py`da niyat sifatida
yozilgan — asosiy mexanizm (`WalletService`ning mavjud
`SELECT ... FOR UPDATE` qulfi, Phase 10'dan) tuzilishi jihatidan
xavfsiz, lekin haqiqiy parallel yuk ostida bajarilmadi — bu sandboxda
jonli Postgres yo'q, har bir oldingi fazaning halollik izohi kabi.

## 22. Admin Panel, Analytics, AI & Platform Intelligence (Phase 19)

To'liq texnik asoslash `docs/database.md` §22'da; bu yerda faqat
biznes-qoida darajasidagi qaror va sabablar. Explore-agent surveyi
ko'rsatdiki, admin yadrosi (RBAC, audit log, platform settings, feature
flags, farmer/driver verifikatsiya, mahsulot/kategoriya moderatsiyasi,
buyurtma/yetkazish admin ko'rinishlari) va Phase 15'ning analitika
sirtining katta qismi allaqachon to'liq qurilgan; bu faza faqat nom
kelishmovchiliklarini hujjatlashtiradi, haqiqiy ko'rinish/majburlash
bo'shliqlarini yopadi va genuinely yangi qismlarni (fraud scoring, AI
qatlami, admin MFA, GDPR so'rovlari, A/B testing) qo'shadi.

**RBAC nomlanishi — qayta nomlanmadi, kengaytirildi (invariant #104):**
spec'ning rol/permission nomlari (FINANCE_ADMIN/SUPPORT_ADMIN va h.k.,
`users.write`/`orders.manage`/`finance.read`) mavjud Phase 11 RBAC'ning
o'zgacha (lekin funksional jihatdan teng) nomlari bilan mos kelmaydi.
Qayta nomlanmadi — bu ancha keng ta'sir doirasiga ega, funksional foyda
bermaydigan o'zgarish bo'lardi (`Permission.code`ning o'zi "hech qachon
qayta nomlanmasin" deb belgilagan). Yangi Phase 19 permission kodlari
mavjud `resource.action` konvensiyasiga amal qiladi, spec'ning so'zma-so'z
satrlariga emas.

**Fraud/risk scoring — qoidaga asoslangan, MVP (invariant #105):**
`RiskScoringService` har bir entity (user yoki order) uchun 0-100 ballik
skorni talab bo'yicha qayta hisoblaydi — uzluksiz ishlaydigan classifier
emas, chunki hozircha o'qitish uchun labellangan ma'lumot yo'q (spec §72
o'zi shunday deydi). Har bir qoida (5 ta muvaffaqiyatsiz to'lov/10
daqiqa → +30, bitta qurilmada 10+ akkaunt → +40, g'ayrioddiy qaytarish
faolligi → +25, va boshqalar) `signals` maydonida saqlanadi — admin
nafaqat skorni, balki *nima uchun* ekanligini ham ko'radi. "Qurilma
fingerprint" mavjud push-notification `UserDevice.device_token`
registridan (Phase 9) foydalanadi — yangi client-side kuzatuv qo'shish
o'rniga, xavfsizroq (privacy-safe) yechim, garchi haqiqiy fingerprint'ga
qaraganda quyiroq aniqlikda bo'lsa ham.

**AI qatlami — qoidaga asoslangan fallback, bu "vaqtinchalik" emas, aynan
yetkaziladigan mahsulot (invariant #106):** loyihada hech qanday haqiqiy
LLM integratsiyasi yo'q (API kalit yo'q, AI client dependency yo'q) —
lekin bu vaqt yetishmovchiligi tufayli qisqartirilgan joy emas: spec
§59/§135 aynan "AI ishlamasa — simple moving average" / "AI xato bersa —
qoidaga asoslangan tizim, hech qachon crash bo'lmasin" deb talab qiladi,
va har bir AI-aloqador funksiya (forecast, narx tavsiyasi, admin
yordamchisi) aynan shu fallback ustida qurilgan — kelajakda almashtirish
kutilayotgan stub emas. Admin yordamchisi (`AIAssistantService`) faqat
oldindan tanilgan savol shakllariga mos keladi va mavjud analitika
so'rovlariga yo'naltiradi — noma'lum savolga halol "tushunmadim" javobi
beriladi, o'ylab topilgan statistika emas. Bu spec §131'ning
"hallucination protection" talabini aynan shu tarzda qondiradi: bu yerda
hech qanday generativ qadam yo'q, shuning uchun hech narsa "o'ylab
topilmaydi" — faqat oldindan belgilangan lookup'lar bor.

**Admin MFA — qo'shimcha dependency'siz TOTP (invariant #107):**
`AdminUser.two_factor_enabled` Phase 11'dan beri sxema stub sifatida
mavjud edi, hech narsa uni qo'llab-quvvatlamasdi. `app/core/totp.py`
RFC 6238'ni stdlib `hmac`/`hashlib` bilan qo'lda amalga oshiradi
(RFC'ning o'zining test vektoriga qarshi tekshirilgan) — `pyotp`
qo'shish o'rniga. Sir Fernet bilan shifrlangan holda saqlanadi
(`cryptography` allaqachon `python-jose[cryptography]`ning tranzitiv
bog'liqligi, yangi paket qo'shilmagan). Login endi ixtiyoriy `mfa_code`
qabul qiladi — birinchi urinishda yo'q bo'lsa va akkauntda MFA yoqilgan
bo'lsa, `MFA_CODE_REQUIRED` qaytariladi.

**GDPR so'rovlari — export sinxron, deletion har doim admin ko'rib
chiqishi kerak (invariant #108):** export darhol qayta ishlanadi (bitta
foydalanuvchining o'z ma'lumoti kichik) va asosiy profil + rol-xos
maydonlar + faollik xulosasini o'z ichiga oladi — har bir jadvalning
bayt-bayt nusxasi emas (bu ancha katta ish bo'lardi, ataylab
qoldirilgan). Deletion so'rovi hech qachon avtomatik bajarilmaydi —
tasdiqlash hisobni deaktivatsiya qiladi (qaytarib bo'ladigan), lekin
qatorlarni o'chirmaydi yoki tozalamaydi, chunki to'lov/ledger/soliq
ma'lumotlari retention qoidalari asosida saqlanishi kerak bo'lishi
mumkin (spec §107ning o'zi shu haqda ogohlantiradi).

**A/B testing — faqat arxitektura (invariant #109):** `ExperimentService.
variant_for()` haqiqiy, deterministik (SHA-256 hash-bucketing, foydalanuvchi
uchun barqaror) ishlaydigan mantiq, lekin bu kodbazada hozircha ikkita UI
variantiga bo'linadigan hech qanday joy yo'q — shuning uchun hech bir
endpoint uni hali chaqirmaydi. Bo'lmagan ikkinchi variantni boshqarish
uchun kod yozish o'lik kod bo'lardi.

**Yopilgan ko'rinish/majburlash bo'shliqlari (invariant #110):** admin
escrow API va commission-rule CRUD (Phase 18 modeli/servisi bor edi,
endpoint yo'q edi), mahsulot moderatsiyasida rejection_reason majburiy
qilindi (spec §18 avval hech qachon amalga oshirilmagan edi), driver
reassignment'da reason majburiy qilindi (spec §26), hujjat darajasidagi
approve/reject (`FarmerDocument.status` ustuni bor edi, uni o'zgartiradigan
endpoint yo'q edi), buyer business verification (`BuyerProfile`da umuman
verifikatsiya holat mashinasi yo'q edi — endi bor, lekin faqat ko'rib
chiqish uchun, checkout/RFQ hali unga bog'liq emas, bu ataylab qilingan
qaror).

**Ataylab ochiq qoldirilgan yoki qoldirilgan narsalar:** admin/farmer/buyer
frontend Phase 19'ning hech bir yangi sirti uchun qurilmadi — Phase
16/17/18'ning backend-to'liq funksiyalari uchun ham hali admin frontend
yo'q, bu uch fazadan davom etayotgan izchil qaror. Literal CPU/RAM/API
latency monitoring, literal ko'lamdagi performance maqsadlari (dashboard
<1s, analytics <2s, qidiruv <300ms, risk scoring <500ms) va to'liq
concurrency/xavfsizlik test matritsasi (spec §136-140) haqiqiy yuk ostida
bajarilmadi — bu sandboxda jonli Postgres/Redis/trafik yo'q, har bir
oldingi fazaning halollik izohi kabi; `tests/test_phase19_admin_db.py`
yangi kritik stsenariylarning ketma-ket qismini qamrab oladi, lekin
haqiqiy DB'ga qarshi ishga tushirilmadi. "Delivery-failure-spike" alohida
alert metrikasi sifatida qo'shilmadi — bu sxemada mavjud `no_driver_rate`
bilan matematik jihatdan bir xil bo'lardi (ikkalasi ham
`DeliveryRequestStatus.FAILED`ga tayanadi), shuning uchun uni qo'shish
sof dublikatsiya bo'lardi, yangi signal emas.
