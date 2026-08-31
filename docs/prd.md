# Agrosotib — Product Requirements Document (PRD)

## 1. Vizyon

Agrosotib — fermerlarni, biznes xaridorlarni (restoran, do'kon, supermarket, kafe, oshxona) va yuk tashuvchi haydovchilarni bitta B2B marketplace + logistics platformasida birlashtiruvchi tizim.

**Asosiy prinsip — uch tomonlama foyda:**
- Fermerga — mahsulotini yaxshi narxda, kengroq auditoriyaga sotish imkoni.
- Biznesga (xaridorga) — yangi mahsulotni ishonchli manbadan, yaxshi narxda olish imkoni.
- Haydovchiga — bo'sh vaqtida yuk topib, qo'shimcha daromad topish imkoni.

## 2. Muammo

Hozirda fermerlar mahsulotini sotish uchun vositachilarga bog'liq, narx shaffof emas, xaridorlar (restoran/do'kon) ishonchli va barqaror ta'minotchi topishda qiynaladi, logistika esa alohida, tartibsiz muammo. Agrosotib bu uchala muammoni bitta platformada hal qiladi.

## 3. Biznes modeli

```
FERMER → AGROSOTIB → XARIDOR
FERMER → HAYDOVCHI → XARIDOR (kerak bo'lganda)
```

Xaridor mahsulotni uchta usulda oladi:
1. **Pickup** — o'zi fermerdan olib ketadi.
2. **Farmer delivery** — fermer o'zi yetkazadi.
3. **Agrosotib driver** — platforma haydovchi biriktiradi (Yandex Go uslubidagi taklif/qabul tizimi).

Daromad manbai: **komissiya** (default 7%, sozlanadigan) + kerak bo'lsa alohida delivery to'lovi.

## 4. Foydalanuvchi rollari va maqsadlari

### 4.1 Farmer
Maqsad: mahsulotini tez va yaxshi narxda sotish.
- Ro'yxatdan o'tish, profil va ferma ma'lumotlarini kiritish
- Mahsulot joylash (narx, miqdor, rasm, manzil, hosil sanasi)
- Buyurtmalarni qabul qilish/rad etish, statusini kuzatish
- Daromad va reytingni ko'rish

### 4.2 Buyer (restoran/do'kon/supermarket/kafe/oshxona/boshqa biznes)
Maqsad: ishonchli ta'minotchidan yaxshi narxda mahsulot olish.
- Qidiruv, filter (kategoriya, narx, masofa, miqdor, reyting), solishtirish
- Savat, checkout, delivery usulini tanlash
- Buyurtmani tracking qilish, fermer/haydovchini baholash

### 4.3 Driver
Maqsad: bo'sh vaqtda yuk topib pul ishlash.
- Ro'yxatdan o'tish (shaxsiy + avtomobil ma'lumotlari, hujjatlar)
- Online/offline, available/busy status
- Yaqin yuklarni ko'rish, push notification orqali yangi ish haqida xabar olish
- Qabul/rad etish, statusni yangilash (oldim → yo'lda → yetkazdim)
- Daromad va reytingni ko'rish

### 4.4 Admin
Maqsad: platformani boshqarish va nazorat qilish.
- User/farmer/driver tasdiqlash, mahsulot moderatsiyasi
- Buyurtma, logistika, to'lov, komissiya monitoringi
- Shikoyatlar, statistika, blok/unblock

To'liq role tavsifi uchun `docs/business-logic.md` va loyihaning original spec hujjatiga qarang.

## 5. Asosiy foydalanuvchi oqimlari (flows)

1. **Farmer onboarding:** ro'yxat → admin tasdig'i → mahsulot joylash → mahsulot ko'rinadigan bo'lish
2. **Buyer order:** qidiruv → mahsulot tanlash → savat → checkout (delivery usuli) → to'lov → tracking → baholash
3. **Driver matching:** order yaratiladi (Agrosotib driver tanlansa) → nearby driver'lar qidiriladi → score bo'yicha taklif yuboriladi → driver accept/reject → assign → pickup → in transit → delivered
4. **Admin moderation:** yangi farmer/driver → hujjatlarni ko'rish → tasdiqlash/rad etish

## 6. Lokalizatsiya

- Birinchi til: **o'zbek**, valyuta: **UZS**
- Arxitektura keyinchalik rus/ingliz tilini qo'shishga tayyor bo'lishi kerak (i18n-ready, hardcoded matnlarsiz)
- UX: sodda navigatsiya, katta tugmalar, minimal matn — kam texnik savodli foydalanuvchilar uchun ham qulay

## 7. MVP scope va out-of-scope

To'liq ro'yxat: [mvp.md](mvp.md). Qisqacha: AI (demand/price prediction, route optimization), real payment gateway integratsiyasi, ko'p tillilik va murakkab dynamic pricing — MVP dan **tashqarida**, lekin arxitektura ularga tayyor bo'lishi kerak.

## 8. Muvaffaqiyat mezonlari (MVP uchun)

- Faol fermerlar soni va joylangan mahsulotlar soni
- Yakunlangan buyurtmalar foizi (completed / total)
- Driver acceptance rate (taklif qilingan joblardan necha foizi qabul qilingandi)
- O'rtacha order-to-delivery vaqti
- GMV (Gross Merchandise Value) va platforma komissiya daromadi
- Farmer/Buyer/Driver retention (qayta ishlatish darajasi)

## 9. Risklar va cheklovlar

- OTP/SMS provayder O'zbekistonda ishonchli bo'lishi kerak — abstraction qatlami bilan almashtirilishi mumkin bo'lsin
- To'lov integratsiyasi mahalliy provayderlarga bog'liq — MVP da mock, keyin almashtiriladi
- Geolocation aniqligi past internet/GPS sharoitida (qishloq joylar) — fallback (manzil matni bilan) ko'zda tutilsin
