<!--
LEGAL DISCLAIMER (remove only after real legal review): bu hujjat
dasturchi tomonidan tayyorlangan DRAFT — malakali yurist (O'zbekiston
Respublikasining "Shaxsga doir ma'lumotlar to'g'risida"gi qonuni va
tegishli me'yoriy hujjatlarga muvofiq) tomonidan ko'rib chiqilmaguncha
haqiqiy foydalanuvchilarga nisbatan qo'llanilmasin. Bu Phase 20 spec
§150'ning "Create Privacy Policy" talabini bajarish uchun tuzilgan
boshlang'ich matn, yakuniy huquqiy hujjat emas.
-->

# Agrosotib — Maxfiylik siyosati

**Amal qilish sanasi:** [to'ldiriladi] | **Versiya:** 1.0 (Phase 20 draft)

## 1. Ushbu siyosat nimani qamrab oladi

Ushbu Maxfiylik siyosati Agrosotib platformasi (veb-sayt, mobil ilova,
API) orqali fermer, xaridor, haydovchi va admin foydalanuvchilarning
shaxsga doir ma'lumotlari qanday yig'ilishi, ishlatilishi, saqlanishi va
himoyalanishini tushuntiradi.

## 2. Biz yig'adigan ma'lumotlar

- **Identifikatsiya**: to'liq ism, telefon raqami (OTP orqali
  tasdiqlanadi), rol (fermer/xaridor/haydovchi).
- **Biznes ma'lumotlari**: fermer uchun biznes nomi va hujjatlari
  (ID, biznes hujjati, ferma sertifikati); xaridor uchun kompaniya nomi,
  biznes turi, STIR (agar berilgan bo'lsa); haydovchi uchun transport
  vositasi va hujjatlari.
- **Joylashuv**: manzil (yetkazib berish uchun), haydovchi uchun
  real-vaqtda GPS joylashuvi (faqat faol yetkazib berish davomida).
- **Moliyaviy**: to'lov tarixi, hamyon balansi, pul yechish manzili
  (bank hisobi/karta raqami — **xom karta ma'lumotlari hech qachon
  saqlanmaydi**, faqat to'lov provayderi orqali qayta ishlanadi).
- **Texnik**: qurilma identifikatori (push-bildirishnomalar uchun), IP
  manzil (xavfsizlik va firibgarlikka qarshi kurash uchun), foydalanish
  jurnallari.
- **Aloqa**: chat xabarlari, qo'llab-quvvatlash so'rovlari.

## 3. Ma'lumotlarni qanday ishlatamiz

- Platforma xizmatlarini ko'rsatish (buyurtma, to'lov, yetkazib berish).
- Hisob xavfsizligi (OTP, firibgarlikni aniqlash — `RiskScoringService`).
- Foydalanuvchi bilan aloqa (buyurtma yangilanishlari, xavfsizlik
  ogohlantirishlari).
- Platformani yaxshilash (analitika — **shaxsni aniqlaydigan darajada
  emas**, agregatlangan ko'rsatkichlar sifatida).
- Qonuniy talablarga muvofiqlik (soliq, moliyaviy hisobot).

## 4. Ma'lumotlarni minimallashtirish (spec §53)

Biz faqat xizmat ko'rsatish uchun zarur bo'lgan ma'lumotlarni yig'amiz.
Masalan: oddiy foydalanuvchi (xaridor/fermer/haydovchi) uchun parol
umuman yig'ilmaydi va saqlanmaydi — kirish faqat telefon+OTP orqali
amalga oshiriladi.

## 5. Ma'lumotlarni kim bilan bo'lishamiz

- **To'lov provayderi** — to'lovni amalga oshirish uchun zarur
  ma'lumotlar (xom karta ma'lumotlari hech qachon Agrosotib serverlariga
  yetib bormaydi).
- **Yetkazib berish** — buyurtma bilan bog'liq manzil/telefon,
  faqat tayinlangan haydovchiga.
- **Qonuniy talab** — sud qarori yoki qonuniy majburiyat asosida vakolatli
  organlarga.
- Biz sizning ma'lumotlaringizni **hech qachon sotmaymiz**.

## 6. Ma'lumotlarni saqlash muddati

Hisob faol bo'lgan davrda; hisob o'chirilgandan keyin moliyaviy/soliq
yozuvlari qonun talab qilgan muddat davomida saqlanadi (masalan, moliyaviy
hujjatlar uchun odatda bir necha yil — aniq muddat mahalliy soliq
qonunchiligiga muvofiq belgilanadi). Xom analitika hodisalari
(`analytics_events`) standart holatda 18 oy saqlanadi, keyin avtomatik
tozalanadi.

## 7. Sizning huquqlaringiz

- **Ma'lumotlaringizni ko'rish/eksport qilish**: `/users/me/data-export`
  orqali o'z ma'lumotlaringizning nusxasini so'rashingiz mumkin.
- **Hisobni o'chirishni so'rash**: `/users/me/data-deletion` orqali —
  so'rovingiz admin tomonidan ko'rib chiqiladi; moliyaviy/soliq
  yozuvlari qonuniy saqlash muddati tugagunga qadar saqlanishi mumkin
  (§6ga qarang).
- **Tuzatish**: profil ma'lumotlaringizni istalgan vaqtda yangilashingiz
  mumkin.

## 8. Xavfsizlik

Parollar bcrypt bilan xeshlanadi (faqat admin hisoblari uchun — oddiy
foydalanuvchilarda parol umuman yo'q). OTP kodlari SHA-256 bilan
xeshlangan holda saqlanadi. Barcha aloqa HTTPS orqali shifrlangan
(production muhitida). To'liq texnik tafsilot: `docs/SECURITY.md`.

## 9. Bolalar

Agrosotib B2B (biznes-biznes) platformasi — 18 yoshdan kichik shaxslar
uchun mo'ljallanmagan.

## 10. Ushbu siyosatga o'zgartirishlar

Muhim o'zgarishlar haqida foydalanuvchilarga bildirishnoma orqali xabar
beriladi. Amal qilish sanasi har bir yangilanishda ko'rsatiladi.

## 11. Bog'lanish

Maxfiylik bilan bog'liq savollar uchun: [email/kontakt to'ldiriladi].
