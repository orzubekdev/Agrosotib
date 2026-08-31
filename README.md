# Agrosotib

B2B agricultural marketplace + logistics platform — fermerlar, xaridorlar (restoran/do'kon/supermarket) va haydovchilarni bitta tizimda birlashtiradi.

> Fermer → Agrosotib → Xaridor, kerak bo'lsa Fermer → Haydovchi → Xaridor.

## Holat

✅ **Phase 1-20 (barchasi) tugallandi** — bu Agrosotib v1.0'ning FINAL bosqichi. Backend: Project setup, Database, Authentication & Authorization, Farmer module, Buyer module, Products & Cart, Orders & Checkout, Driver & Logistics Engine, Realtime Tracking & Notification Engine, Payment/Wallet & Financial Ledger, Admin Panel/Analytics & Platform Management, Marketplace/Search/Cart & Checkout Engine, Driver Marketplace & Smart Dispatch Engine, Communication/Chat/Notifications & Support System, Analytics/BI & Business Intelligence, Smart Dispatch & Dynamic Pricing Engine, Marketplace/Product Discovery & B2B Ordering Engine, Payment/Wallet/Escrow & Financial System, Admin Panel/Analytics/AI & Platform Intelligence, **Production/Security/Deployment/QA & Launch**. Yetkazib berish so'rovi uchun kengaytiruvchi radiusda (5→30km) mos haydovchilar topiladi va ranking score bo'yicha eng yaxshi 3-5 taga taklif yuboriladi (race-safe accept, Idempotency-Key, rate-limit, 30s expiration); qabul qilingandan so'ng arrived→pickup→start→complete (kod bilan) bosqichlari, driver bekor qilsa yoki rad etsa (cooldown bilan) avtomatik qayta qidiruv, qidiruv butunlay muvaffaqiyatsiz bo'lsa buyer qayta urinishi yoki bekor qilishi mumkin; haydovchiga taklif taqdim etilganda o'z ulushi (to'liq narx emas) oldindan ko'rinadi, shikoyat (complaint) tizimi ham shu bosqichda qo'shildi (tafsilot: [docs/api.md](docs/api.md) §17, [docs/database.md](docs/database.md) §16, [docs/business-logic.md](docs/business-logic.md) §16). Har bir order-status o'zgarishi bitta transaction ichida event-log + outbox yozadi va commit bo'lgach generic `/api/v1/ws` orqali (`user`/`order`/`delivery`/`driver`/`conversation` kanallari, avtorizatsiya bilan) realtime push qilinadi; notification center (`/notifications`, header'dagi 🔔), preferences, push device registry, SLA monitoring + admin dead-letter/realtime dashboard mavjud (tafsilot: [docs/api.md](docs/api.md) §11, [docs/database.md](docs/database.md) §12). To'lov muvaffaqiyatli bo'lganda double-entry financial ledger (`financial_transactions`) yoziladi, farmer/driver/platform uchun wallet (pending→available lifecycle) yuritiladi, `/farmer/wallet` va `/driver/wallet` sahifalarida balans+tranzaksiya tarixi ko'rinadi va pul yechish (payout) so'ralishi mumkin, buyer esa `/buyer/refunds`dan (yoki buyurtma sahifasidagi "Qaytarish so'rash" tugmasidan) to'liq/qisman qaytarish so'rashi mumkin — barchasi `MockPaymentProvider` ustida, webhook signature+idempotency va admin reconciliation bilan (tafsilot: [docs/api.md](docs/api.md) §14, [docs/business-logic.md](docs/business-logic.md) §13, [docs/database.md](docs/database.md) §13). To'liq **admin panel** (`http://localhost:3001`) ham ishlaydi — email+parol bilan alohida login (6 ta RBAC rol: SUPER_ADMIN/ADMIN/MODERATOR/FINANCE_MANAGER/LOGISTICS_MANAGER/SUPPORT_MANAGER, legacy `User(role=ADMIN)` bilan backward-compatible), dashboard, foydalanuvchi/fermer/haydovchi/mahsulot/kategoriya/buyurtma/yetkazish boshqaruvi (driver qayta tayinlash bilan), moliya (to'lov/qaytarish/pul-yechish), 8 ta analitika bo'limi, moliyaviy hisobot + CSV/XLSX eksport, audit log, global qidiruv, platform settings + feature flags + maintenance mode va tizim monitoring (tafsilot: [docs/api.md](docs/api.md) §15, [docs/business-logic.md](docs/business-logic.md) §14, [docs/database.md](docs/database.md) §14). Endi **umumiy chat tizimi** to'rtta suhbat turini (buyer↔farmer/buyer↔driver/farmer↔driver/support) bitta `conversations`/`messages` yechimi orqali qamrab oladi (`delivery_messages`/`support_ticket_messages`ning o'rnini bosadi), attachment'lar (imzolangan URL), edit/delete/report/block, presence + typing bilan; **support tickets** endi shu chat tizimi ustida ishlaydi (avtomatik ticket raqami, SLA + eskalatsiya, admin uchun ichki eslatmalar); bildirishnomalar endi **turga xos override**larga, shablon-asosidagi mazmunga va admin **e'lonlar (announcements)**iga ega; sessiyalar boshqaruvi, telefon o'zgartirish, email tasdiqlash va xavfsizlik ogohlantirishlari (yangi qurilmadan kirish) ham qo'shildi (tafsilot: [docs/api.md](docs/api.md) §18, [docs/database.md](docs/database.md) §17, [docs/business-logic.md](docs/business-logic.md) §17). Endi to'liq **analytics & BI tizimi** ham ishlaydi — 25 turdagi analytics event xom oqimi (idempotent), GMV/revenue/AOV/region/driver-leaderboard/category/demand-supply/dispatch/distribution/peak-hours/monthly-cohort analitikasi, haydovchi onlayn sessiyalari (`driver_sessions`) orqali haqiqiy utilization, kunlik moliyaviy reconciliation (order- vs ledger-asoslangan GMVni solishtirib, kelishmasa CRITICAL alert chiqaradi), matn-asoslangan hudud aniqlash (`RegionResolver`, 14 viloyat), analytics alert tizimi (`/admin/alerts`), rejalashtirilgan hisobotlar va endi PDF formatida + katta hajmli (100k+ qator) oqim-asoslangan CSV/XLSX eksport, `/driver/analytics`, `/farmer/analytics`, `/buyer/analytics` self-service sahifalari va admin `/analytics` grafiklar bilan kengaytirilgan (tafsilot: [docs/api.md](docs/api.md) §19, [docs/database.md](docs/database.md) §18, [docs/business-logic.md](docs/business-logic.md) §18). Endi **smart dispatch va dinamik narxlash** ham ishlaydi — yetkazish narxi endi ixtiyoriy `PricingRule`/`SurgeRule` asosida (peak/night surcharge + demand/supply surge, floor/ceiling bilan) hisoblanadi va driver birinchi qabul qilgan zahoti muzlaydi (`pricing_version` bilan kuzatiladi); haydovchi topilmasa avtomatik narx oshirish bilan qayta urinadi, har bir dispatch qarori `dispatch_logs`ga yoziladi, GPS anomaliya (imkonsiz tezlik/joylashuv sakrashi/soxta harakatsizlik) avtomatik belgilanadi, takroriy bekor qilish jarimalanadi, haydovchi sifat balli (`DriverQualityService`) o'qish vaqtida hisoblanadi, yetkazishga ixtiyoriy foto/imzo dalili qo'shish mumkin, va admin uchun yangi `/admin/dispatch` (jonli holat, majburiy retry/cancel, audit log) + `/admin/pricing` (narx qoidalari CRUD + narx va dispatch simulyatorlari) panellari qo'shildi (tafsilot: [docs/api.md](docs/api.md) §20, [docs/database.md](docs/database.md) §19, [docs/business-logic.md](docs/business-logic.md) §19). Endi **marketplace va B2B buyurtma tizimi** ham to'liq — wholesale narx tier'lari (miqdorga qarab avtomatik narx), mahsulotda SKU/quality_grade/origin_region/expiry_date, kategoriya daraxti, qidiruvda kirill/lotin normalizatsiyasi (`pomidor`↔`помидор`) + freshness/quality filtrlari, mahsulot shikoyati, narx va zaxira o'zgarish tarixi, to'liq B2B **RFQ → Quote → Accept → Order** muzokara oqimi, recurring order arxitekturasi, har bir buyurtma uchun avtomatik **invoice + PDF**, fermer uchun fonda ishlaydigan **CSV bulk import** (qatorlab xato hisoboti bilan) va Redis kesh (kategoriya/mahsulot/qidiruv/mashhur mahsulotlar) qo'shildi — **frontend (admin/farmer/buyer sahifalari) bu bosqichda hali qurilmagan**, backend to'liq va tekshirilgan (tafsilot: [docs/api.md](docs/api.md) §21, [docs/database.md](docs/database.md) §20, [docs/business-logic.md](docs/business-logic.md) §20). Endi **escrow va nizo (dispute) tizimi** ham ishlaydi — farmerning daromadi buyurtma tugagach endi escrow orqali chiqariladi (standart `escrow_release_delay_hours=0` bilan avvalgi darhol-chiqarish xatti-harakati o'zgarishsiz saqlanadi, faqat admin sozlasa haqiqiy ushlab-turish ishga tushadi), buyer to'langan buyurtma bo'yicha nizo ocha oladi (`/buyer/orders/{id}/disputes`) — bu escrow chiqarishni muzlatadi, admin esa to'liq/qisman qaytarish, mablag'ni chiqarish yoki rad etish bilan hal qiladi (mavjud Refund oqimi orqali, qayta yozilmasdan); ixtiyoriy komissiya qoidasi (`CommissionRule`, seller_type/category bo'yicha, mos kelmasa flat stavkaga tushadi) va `Payment.commission_rate_snapshot`ning to'liq o'qish-tomoni ulanishi (buyurtma tugashi/bekor qilish/escrow chiqarishi/refund clawback — barchasi to'lov vaqtidagi muzlatilgan stavkani ishlatadi) qo'shildi; pul yechish endi spec nomi bo'yicha `/withdrawals`dan ham amalga oshiriladi (mavjud Payout tizimi ustidan wrapper, qayta urinish imkoniyati bilan), buyer uchun ham wallet (`/buyer/wallet`) qo'shildi — **frontend bu bosqichda ham qurilmagan**, backend to'liq va tekshirilgan (tafsilot: [docs/api.md](docs/api.md) §22, [docs/database.md](docs/database.md) §21, [docs/business-logic.md](docs/business-logic.md) §21). Endi **fraud/risk scoring va AI qatlami** ham ishlaydi — qoidaga asoslangan risk skorlash (`/admin/risk/*`, 0-100 ball, foydalanuvchi va buyurtma darajasida), AI forecast/narx-tavsiya/tavsiyalar/admin-yordamchisi (`/ai/*`) — hech qanday haqiqiy LLM integratsiyasisiz, to'liq moving-average/qoidaga asoslangan fallback ustida (spec'ning o'zi shuni talab qiladi: "AI ishlamasa ham tizim ishlashi kerak"); admin uchun endi ixtiyoriy TOTP MFA (`/admin/auth/mfa/*`), foydalanuvchilar uchun GDPR ma'lumot eksporti/o'chirish so'rovi (`/users/me/data-*`), A/B testing arxitekturasi qo'shildi; Phase 18'da qurilgan, lekin ko'rinmas qolgan escrow va commission-rule endi to'liq admin CRUD'ga ega (`/admin/escrows`, `/admin/commission-rules`); mahsulot moderatsiyasida rad etish sababi endi majburiy, xuddi shunday driver qayta tayinlashda ham; buyer uchun business verification, fermer hujjatlari uchun tasdiqlash/rad etish qo'shildi; analitikaga DAU/WAU/MAU, mahsulot funnel (VIEW→CART→ORDER→PAYMENT→COMPLETED), tashlab ketilgan savat/checkout va natija bermagan qidiruvlar kuzatuvi qo'shildi — **frontend bu bosqichda ham qurilmagan** (Phase 16/17/18 bilan izchil), backend to'liq va tekshirilgan (tafsilot: [docs/api.md](docs/api.md) §23, [docs/database.md](docs/database.md) §22, [docs/business-logic.md](docs/business-logic.md) §22).

**Phase 20 (final)**: git repository ishga tushirildi (`main`/`develop` branch strategy), CI/CD pipeline yozildi (`.github/workflows/ci.yml` — hali ishga tushirilmagan, GitHub remote yo'q), production Dockerfile + nginx HTTPS config, security headers (HSTS/CSP), global xato handler + `/ready` endpoint, qidiruv/webhook rate-limit, admin parol siyosati, secret-scanning config, va to'liq hujjatlar to'plami — [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), [docs/SECURITY.md](docs/SECURITY.md), [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md), [docs/RUNBOOK.md](docs/RUNBOOK.md), [docs/PAYMENTS.md](docs/PAYMENTS.md), [docs/LOGISTICS.md](docs/LOGISTICS.md), [docs/AI.md](docs/AI.md), [docs/ADMIN.md](docs/ADMIN.md), [CHANGELOG.md](CHANGELOG.md), va `docs/policies/` (Maxfiylik siyosati, Foydalanish shartlari, Fermer/Haydovchi qoidalari, Qaytarish siyosati, FAQ — huquqiy ko'rib chiqilmagan draft). **Yakuniy xulosa: [docs/LAUNCH_READINESS.md](docs/LAUNCH_READINESS.md) — LAUNCH BLOCKED** (kod darajasida jiddiy kamchilik topilmadi, lekin jonli infratuzilma — backup/restore, load test, xavfsizlik penetration testi, CI ijrosi — bu sandbox'da mavjud emasligi sababli tasdiqlanmagan; batafsil sabab va keyingi qadamlar shu hujjatda).

## Ishga tushirish (development)

```bash
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env
cp admin/.env.example admin/.env
cp infra/.env.example infra/.env

cd infra
docker compose up --build
```

- Backend (health check): http://localhost:8000/health — Swagger: http://localhost:8000/docs
- Frontend: http://localhost:3000
- Admin: http://localhost:3001
- Nginx (barchasini bitta portda birlashtiradi): http://localhost

Mobile (Flutter) alohida ishga tushiriladi:
```bash
cd mobile
flutter pub get
flutter run
```

### Database (migratsiya + seed)

```bash
cd backend
alembic upgrade head        # sxemani yaratish
python -m scripts.seed      # kategoriyalar + test farmer/buyer/driver/admin
```

Testlarni ishga tushirish (alohida `agrosotib_test` bazasi kerak):
```bash
cd infra && docker compose up -d postgres
cd ../backend
pip install -r requirements-dev.txt
pytest
```

Tafsilotlar: [docs/database.md](docs/database.md).

### Auth oqimini qo'lda sinash

Development'da (`OTP_PROVIDER=console`) OTP kod backend logiga yoziladi:

```bash
curl -X POST http://localhost:8000/api/v1/auth/send-otp \
  -H "Content-Type: application/json" -d '{"phone": "+998901234567"}'
# backend logida: "OTP for +998901234567: 483921"

curl -X POST http://localhost:8000/api/v1/auth/verify-otp \
  -H "Content-Type: application/json" \
  -d '{"phone": "+998901234567", "code": "483921"}'
# -> access_token, refresh_token, user (role: null bo'lsa yangi user)

curl http://localhost:8000/api/v1/auth/me \
  -H "Authorization: Bearer <access_token>"
```

Yangi user bo'lsa, avval rolni tanlash kerak (`role: null` bo'lganda):
```bash
curl -X POST http://localhost:8000/api/v1/auth/select-role \
  -H "Authorization: Bearer <access_token>" -H "Content-Type: application/json" \
  -d '{"role": "FARMER", "business_name": "Abdulloh Agro"}'
```

### Farmer/Buyer modulini brauzerda sinash

Backend + frontend ishga tushgandan so'ng http://localhost:3000/login ga o'ting, telefon
raqamingizni kiriting, backend logidagi OTP kodni kiriting, "Fermer" yoki "Xaridor" rolini
tanlang — sizni mos `/farmer/dashboard` yoki `/buyer/dashboard` ga yo'naltiradi. Xaridor uchun
u yerda profilni to'ldirish, manzil qo'shish (bittasini standart qilib belgilash) va
sevimli fermerlarni ko'rish mumkin.

### Mahsulot va savatni brauzerda sinash

http://localhost:3000/products — hisob ochmasdan ham marketplace'ni ko'rish, qidirish,
kategoriya/narx bo'yicha filtrlash va saralash mumkin (auth talab qilinmaydi). Mahsulot
ustiga bosib detal sahifaga o'tiladi.

Fermer sifatida kirib (`/farmer/products`) "Mahsulot qo'shish" orqali yangi mahsulot yaratish,
so'ng tahrirlash sahifasida (`/farmer/products/{id}/edit`) rasm yuklash va statusni
faollashtirish/nofaol qilish mumkin — mahsulot faqat `APPROVED`+`ACTIVE` fermerlarda darhol
`ACTIVE` bo'ladi, aks holda `DRAFT` sifatida saqlanadi.

Xaridor sifatida mahsulot detal sahifasidan "Savatga qo'shish", so'ng `/cart` sahifasida
miqdorni o'zgartirish, o'chirish va "Buyurtma berish" tugmasi orqali `/buyer/checkout`ga o'tish
mumkin.

### Buyurtma va to'lovni brauzerda sinash

`/buyer/checkout`da yetkazib berish usulini (olib ketish/fermer yetkazadi/kuryer) va — pickup
bo'lmasa — manzilni tanlab "Buyurtmani tasdiqlash"ni bosing; buyurtma guruhi
(`/buyer/order-groups/{id}`) sahifasiga yo'naltirasiz. Undan `/buyer/orders/{id}`ga kirib
"To'lash" tugmasini bosing (mock provider — darhol `PAID` bo'ladi), so'ng status tracking
timeline'ni kuzating.

Fermer sifatida kirib `/farmer/orders`da yangi (to'langan) buyurtmani "Qabul qilish", so'ng
"Tayyorlashni boshlash" va "Tayyor deb belgilash" tugmalari orqali bosqichma-bosqich
o'tkazish mumkin — yoki "Rad etish" orqali bekor qilish (stock avtomatik qaytariladi).

### Haydovchi va yetkazib berishni brauzerda sinash

Yetkazib berish uchun buyurtma `AGROSOTIB_DRIVER` usuli bilan (checkoutda) va farmer "Tayyor
deb belgilash"ni bosgandan keyin mos haydovchilarga taklif yuboriladi. Haydovchi sifatida
kirib avval `/driver/vehicles`da transport qo'shing (yuk sig'imi buyurtma og'irligidan katta
bo'lishi kerak) va admin tomonidan tasdiqlanishi kerak (admin panelda `/drivers` sahifasidan —
pastdagi "Admin panelni brauzerda sinash" bo'limiga qarang). Shundan so'ng
`/driver/dashboard`da "Onlayn bo'lish"ni bosing.

Taklif kelganda `/driver/offers`da 30 soniyalik countdown bilan ko'rinadi — "QABUL QILISH" yoki
"RAD ETISH". Qabul qilingandan so'ng `/driver/deliveries`da joriy yetkazish ko'rinadi:
"Yetib keldim" → "Yukni oldim" → "Yo'lga chiqdim" (bu bosqichda buyerga yetkazib berish kodi
yuboriladi, buyerning `/buyer/orders/{id}` sahifasida "Haydovchi" bo'limida ko'rinadi) →
kodni kiritib "Yetkazildi" deb belgilash. Har bosqichda buyer o'z buyurtma sahifasida
haydovchi ismi/reytingi/transporti va taxminiy yetish vaqtini ko'radi (10 soniyada polling +
`order:{id}` WebSocket kanali orqali darhol yangilanish).

### Realtime va bildirishnomalarni brauzerda sinash

Har uch rol (`/buyer`, `/farmer`, `/driver`) header'ida 🔔 belgisi bor — bosilganda oxirgi 10 ta
bildirishnoma va o'qilmagan son ko'rinadi, "Barchasini ko'rish" `/notifications`ga o'tkazadi (All/
Unread filter, o'qilgan deb belgilash, o'chirish). Backend ulanganda bell WebSocket orqali
(`user:{id}` kanali) darhol yangilanadi — sahifani yangilash shart emas. Haydovchi
`/driver/offers`dagi taklif ro'yxati ham endi `driver:{id}` kanaliga obuna bo'lib, yangi
taklif/bekor qilingan/muddati o'tgan holatlarda avtomatik yangilanadi.

Notification preference'lar (in-app/push/sms/email/telegram) `GET/PUT /api/v1/notification-preferences`
orqali, push device ro'yxatga olish `POST /api/v1/devices` orqali sinaladi (frontend UI hali yo'q,
to'g'ridan-to'g'ri API). Admin uchun `GET /api/v1/admin/realtime` (dashboard xulosasi) va
`GET /api/v1/admin/events/failed` (dead-letter outbox eventlar) — admin panelning `/system`
sahifasida (fon vazifalar/eventlar qismi) ko'rinadi, yoki Swagger (`/docs`) orqali sinaladi.

### To'lov, hamyon, qaytarish va pul yechishni brauzerda sinash

Buyurtma `/buyer/orders/{id}`da "To'lash" tugmasi bosilgach (mock provider — darhol `PAID`
bo'ladi), shu sahifadagi "To'lov holati" blokida endi "Qaytarish so'rash" tugmasi ham chiqadi —
sababni tanlab (masalan "Mahsulot mavjud emas") va ixtiyoriy izoh qoldirib to'liq summani
qaytarishni so'rash mumkin. Yuborilgan so'rovlar holati `/buyer/refunds` sahifasida (Kutilmoqda/
Tasdiqlandi/Qaytarildi/Rad etildi) kuzatiladi. Admin tasdiqlagandan so'ng (hozircha faqat API
orqali — `POST /api/v1/admin/refunds/{id}/approve`, Swagger'da sinaladi) mock provider darhol
qaytaradi va buyer sahifasida "Qaytarilgan: N so'm" ko'rinadi.

Admin tomonidan endi bularning barchasi to'g'ridan-to'g'ri admin panelda (`/refunds`, `/payouts`)
bajarilishi mumkin — quyidagi "Admin panelni brauzerda sinash" bo'limiga qarang.

Fermer sifatida kirib `/farmer/wallet`ga o'ting — "Yechish mumkin"/"Kutilmoqda" balanslari
(buyurtma `COMPLETED` bo'lganda kutilayotgan daromad yechish mumkin bo'lgan balansga o'tadi),
pul yechish so'rovi formasi (summasi + karta raqami) va pastda tranzaksiya/pul-yechish tarixi
ko'rinadi. Haydovchi uchun xuddi shunday `/driver/wallet` — bundan tashqari bugungi/haftalik/
oylik daromad statistikasi ham shu yerda (`/driver/earnings`dagi bilan bir xil ma'lumot,
bitta sahifada birlashtirilgan). Pul yechish so'rovi yuborilgan zahoti summasi
`available_balance`dan darhol yechiladi — admin uni admin panelning `/payouts` sahifasida
keyinroq "Yakunlash" yoki (muvaffaqiyatsiz bo'lsa) "Muvaffaqiyatsiz" deb belgilaydi.

Admin moliya boshqaruvi (`/admin/finance/dashboard`, `/admin/payments`, `/admin/wallets`,
`/admin/transactions`) hali frontendga chiqarilmagan — Swagger (`/docs`) orqali sinaladi;
`/admin/payouts` va `/admin/refunds` esa admin panelda (`/payouts`, `/refunds`) mavjud.

### Admin panelni brauzerda sinash

`python -m scripts.seed` ishga tushirilganda seed admin akkaunt yaratiladi:
`admin@agrosotib.uz` / `Admin12345!` (SUPER_ADMIN roli). http://localhost:3001 ga o'ting,
shu email+parol bilan kiring — chap tomonda 16 bo'limli sidebar (Dashboard/Users/Farmers/
Drivers/Products/Categories/Orders/Deliveries/Payments/Refunds/Payouts/Analytics/Reports/
Support/System/Settings/Audit Log) va yuqorida global qidiruv (foydalanuvchi/buyurtma/
mahsulot/fermer/haydovchi/to'lov bo'yicha, 300ms debounce) ko'rinadi.

Sinash uchun tavsiya etilgan oqim: `/farmers` yoki `/drivers`da "Kutilmoqda" holatidagi
arizani "Tasdiqlash"/"Rad etish"; `/products`da moderatsiya navbatidagi mahsulotni tasdiqlash
yoki sababini tanlab rad etish; `/deliveries`da faol yetkazishni "Qayta tayinlash" (mos
haydovchilar ro'yxatidan birini tanlash — eski haydovchi avtomatik bekor qilinadi); `/refunds`
va `/payouts`da kutilayotgan so'rovlarni ko'rib chiqish; `/analytics`da 8 ta bo'lim (Savdo/
Foydalanuvchilar/Haydovchilar/Fermerlar/Mahsulotlar/Logistika/Voronka/Ushlab qolish) orasida
almashish; `/settings`da "Texnik xizmat rejimi"ni yoqib-o'chirish (yoqilganda admin panelidan
tashqari barcha `/api/v1/*` so'rovlar 503 qaytaradi). Har bir xavfli amal (bloklash/to'xtatish/
rad etish/bekor qilish) tasdiqlash oynasi va — kerak bo'lsa — majburiy sabab maydoni bilan
himoyalangan (spec §65); RBAC ruxsatlari faqat backendda tekshiriladi, shuning uchun boshqa
rolli admin login qilib solishtirish orqali ham sinash mumkin (masalan MODERATOR moliya
bo'limlariga kira olmasligi kerak).

### Marketplace, qidiruv, stock reservation va checkout'ni brauzerda sinash

`/products` sahifasidagi qidiruv qutisiga bosh harflarni yozishni boshlang — pastda
autocomplete ro'yxati chiqadi (masalan "pom" → "Pomidor 1-nav"); qutini bo'sh holda
fokuslasangiz (tizimga kirgan bo'lsangiz) oxirgi qidiruvlaringiz ko'rinadi, har birini `×`
tugmasi bilan o'chirish mumkin. Mahsulot kartasi endi minimal buyurtma miqdori va (agar
sharh bo'lsa) o'rtacha bahoni ham ko'rsatadi.

Mahsulot detal sahifasida (`/products/{slug}`) pastda "Sharhlar" bo'limi bor — buyurtma
`COMPLETED` bo'lgandan so'ng `/buyer/orders/{id}` sahifasidagi "Sharh qoldirish" tugmasi
orqali har bir xarid qilingan mahsulotga alohida baho+izoh qoldirish mumkin (buyer→farmer
reytingidan mustaqil). Mahsulot tugagan bo'lsa ("Mahsulot hozir mavjud emas"), "Mavjud
bo'lganda xabar bering" tugmasi bosiladi — fermer stockni to'ldirganda `PRODUCT_BACK_IN_STOCK`
bildirishnoma keladi.

Checkout paytida har bir order item uchun endi haqiqiy stock reservation yaratiladi (`available_
quantity` checkout'da kamayadi — bu avvalgidek, lekin endi buning sababi `stock_reservations`
jadvalida yozib boriladi: `RESERVED` → to'lov muvaffaqiyatli bo'lsa `SOLD`, yoki 15 daqiqa
ichida to'lov kelmasa fon vazifasi orqali `RELEASED` — miqdor avtomatik qaytariladi). Ko'p
fermerli buyurtma guruhida (`/buyer/order-groups/{id}`) endi "Barcha N ta buyurtma uchun
to'lash" tugmasi bor — bitta bosishda guruhdagi barcha to'lanmagan orderlarni to'laydi (har
biri hali alohida `Payment` va ledger yozuviga ega).

`PICKUP` usuli bilan buyurtma bergan bo'lsangiz, fermer "Tayyor deb belgilash"ni bosgach
`/buyer/orders/{id}`da sariq katakda 6 xonali olib ketish kodi chiqadi — shu kodni fermerga
ko'rsating. Fermer tomonida `/farmer/orders/{id}`da "Olib ketishni tasdiqlash" tugmasi orqali
kodni kiritib buyurtmani to'g'ridan-to'g'ri yakunlaydi (noto'g'ri kod 5 marta urinishdan keyin
bloklanadi). `COMPLETED` buyurtmada "Qayta buyurtma berish" tugmasi bosilsa, shu buyurtmadagi
barcha mahsulotlar (joriy narx/mavjudlik bilan qayta tekshirilib) savatga qo'shiladi.

### Driver marketplace, chat va shikoyatlarni brauzerda sinash

`/driver/offers` sahifasida har bir taklif kartasida endi "Daromadingiz" (haydovchining
haqiqiy ulushi — to'liq narx emas) va taxminiy yetib borish vaqti ko'rsatiladi, qabul
qilishdan oldin. Bir taklifni rad etsangiz, keyingi bir necha daqiqa davomida (sozlanadigan
cooldown) sizga umuman yangi taklif yuborilmaydi — bu shunchaki shu buyurtma uchun emas.

Haydovchi aktiv yetkazishni ochganda (`/driver/deliveries/{id}`) va buyer o'z buyurtmasini
kuzatganda (`/buyer/orders/{id}`, haydovchi tayinlangandan keyin) endi pickup/destination/
joriy joylashuvni ko'rsatuvchi oddiy xarita (OpenStreetMap) va bir-biriga xabar yozish uchun
chat oynasi ko'rinadi — chat yetkazish yakunlangandan keyin faqat o'qish uchun qoladi (Phase
14'da bu chat umumiy `/conversations` tizimiga ko'chirildi, pastga qarang).

Agar buyurtma uchun mos haydovchi topilmasa (`/buyer/orders/{id}`da qizil xabar), "Qayta
qidirish" yoki "Bekor qilish" tugmalaridan birini tanlash mumkin — avval bu holatda buyurtma
abadiy `DRIVER_SEARCHING`da qolib ketardi. Yetkazib berish jarayonida yoki tugagandan keyin
"Haydovchidan shikoyat qilish" tugmasi orqali sabab (kech qolish, qo'pol muomala va h.k.) +
izoh bilan shikoyat yuborish mumkin — admin panelning yangi **Complaints** bo'limida
(`http://localhost:3001/complaints`) ko'rinadi va holatini o'zgartirish/izoh qoldirish mumkin.
Admin **Drivers** ro'yxatidagi "Performance" tugmasi orqali bitta haydovchining tanlangan
sana oralig'idagi statistikasi (bajarilgan yetkazishlar, qabul/bekor qilish foizi, o'rtacha
baho, masofa, daromad) ko'rinadi.

### Chat, support va xavfsizlik sozlamalarini brauzerda sinash

`/messages` sahifasida barcha suhbatlaringiz (buyer↔farmer, buyer↔driver, farmer↔driver,
support) bitta ro'yxatda ko'rinadi — har biri oxirgi xabar va o'qilmagan xabarlar soni bilan;
bittasini bosib ochsangiz (`/messages/{id}`) xabar tarixi, rasm/fayl biriktirish, va bir
xabarni "shikoyat qilish" (report) imkoniyati bor. Xuddi shu komponent endi buyurtma/yetkazish
sahifalaridagi (`/buyer/orders/{id}`, `/farmer/orders/{id}`, `/driver/deliveries/{id}`) barcha
uch turdagi chat oynasi uchun ishlatiladi.

`/support` sahifasida yangi murojaat (ticket) ochish mumkin — yuborilgandan so'ng darhol
avtomatik ticket raqami (`TKT-...`) bilan tasdiqlovchi xabar keladi; `/support/{id}`da admin
javobi bilan yozishmani davom ettirish mumkin. Admin panelning **Support** bo'limida
(`http://localhost:3001/support/{id}`) ticket raqami, SLA muddati (agar eskalatsiya qilingan
bo'lsa qizil belgi bilan) va foydalanuvchiga hech qachon ko'rinmaydigan **ichki eslatmalar**
paneli ko'rinadi; yangi **Announcements** bo'limi (`http://localhost:3001/announcements`)
orqali barcha yoki tanlangan rol (buyer/farmer/driver) uchun e'lon yuborish yoki keyingi
vaqtga rejalashtirish mumkin.

`/settings/notifications`da global kanal sozlamalaridan tashqari har bir bildirishnoma turi
uchun alohida yoqish/o'chirish mumkin (to'lov/xavfsizlik kabi kritik turlar o'chirilmaydi).
`/settings/security`da faol sessiyalar ro'yxati (va ularni masofadan yakunlash), telefon
raqamini o'zgartirish (OTP tasdiqlash bilan) va interfeys tili tanlash joylashgan — yangi
qurilmadan kirilganda xavfsizlik ogohlantirish bildirishnomasi avtomatik yuboriladi.

### Analytics & BI'ni brauzerda sinash

Haydovchi `/driver/analytics` sahifasida o'z ishlash ko'rsatkichini (yakunlangan
yetkazishlar, qabul/bekor qilish darajasi, o'rtacha baho/masofa) hamda bugun/hafta/oy/yil/
barcha-vaqt bo'yicha daromadini (ledgerdan hisoblangan, `/driver/earnings`dagi eski
ko'rsatkichdan mustaqil) ko'radi. Fermer `/farmer/analytics`da savdo umumiy ko'rinishi va
har bir mahsulot bo'yicha ko'rishlar/buyurtmalar/sotilgan/daromad/bekor qilinganlar
jadvalini ko'radi. Xaridor `/buyer/analytics`da o'z buyurtmalari, xarajati, takroriy
buyurtmalari va sevimli kategoriyalarini ko'radi — har uch sahifa ham faqat chaqiruvchining
o'z ma'lumotini ko'rsatadi.

Admin panelning **Analytics** bo'limi (`http://localhost:3001/analytics`) endi "Umumiy
ko'rinish" yorlig'ida davr solishtirish (masalan "+18.5% oldingi davrga nisbatan") bilan
kartochkalarni, "Savdo" yorlig'ida GMV/buyurtma vaqt bo'yicha grafigini (recharts), va
yangi "Hududlar"/"Reyting"/"Oylik kohort" yorliqlarini ko'rsatadi. Yangi **Alerts**
bo'limida (`http://localhost:3001/alerts`) admin metrik+operator+chegara bo'yicha alert
qoida yaratishi (masalan "cancellation_rate > 15"), ishga tushgan alertlarni ko'rishi va
tasdiqlashi mumkin. **Reports** bo'limi endi PDF eksport formatini va "Rejalashtirilgan
hisobotlar" bo'limini ham taqdim etadi — admin bir marta "har kuni/har hafta/har oy"
chastotasida hisobot so'rasa, u avtomatik yaratilib eksportlar ro'yxatiga tushaveradi.

## Hujjatlar

| Hujjat | Tavsif |
|---|---|
| [docs/prd.md](docs/prd.md) | Product Requirements Document — vizyon, userlar, flow'lar, muvaffaqiyat mezonlari |
| [docs/architecture.md](docs/architecture.md) | Tizim arxitekturasi, monorepo struktura, tech stack |
| [docs/database.md](docs/database.md) | Database ERD, PostGIS, indexing strategiyasi |
| [docs/api.md](docs/api.md) | REST API dizayni, endpoint guruhlari, konventsiyalar |
| [docs/mvp.md](docs/mvp.md) | MVP feature ro'yxati (in/out of scope) |
| [docs/business-logic.md](docs/business-logic.md) | Order lifecycle, driver matching algoritmi, pricing, komissiya |
| [docs/roadmap.md](docs/roadmap.md) | 20 phasega bo'lingan development roadmap |

## Tech stack (qisqacha)

- **Backend:** Python, FastAPI, PostgreSQL + PostGIS, SQLAlchemy, Alembic, Redis, Celery, JWT
- **Frontend / Admin:** Next.js, TypeScript, Tailwind CSS
- **Mobile:** Flutter, Dart
- **Maps:** OpenStreetMap + MapLibre/Leaflet
- **Storage:** S3-compatible
- **Notifications:** Firebase Cloud Messaging
- **Infra:** Docker, Docker Compose, Nginx

To'liq tafsilotlar uchun [docs/architecture.md](docs/architecture.md) ga qarang.

## Monorepo struktura

```
agrosotib/
  backend/    # FastAPI xizmati
  frontend/   # Next.js — buyer/farmer web
  mobile/     # Flutter — buyer/farmer/driver app
  admin/      # Next.js — admin panel
  infra/      # Docker, Nginx, deployment configlari
  docs/       # Hujjatlar
```
