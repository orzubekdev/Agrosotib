<!--
LEGAL DISCLAIMER (remove only after real legal review): bu hujjat
dasturchi tomonidan tayyorlangan DRAFT — malakali yurist tomonidan ko'rib
chiqilmaguncha haqiqiy foydalanuvchilarga nisbatan qo'llanilmasin.
-->

# Agrosotib — Haydovchi (yetkazib beruvchi) qoidalari

**Amal qilish sanasi:** [to'ldiriladi] | **Versiya:** 1.0 (Phase 20 draft)

Ushbu hujjat `docs/policies/TERMS_OF_SERVICE.md`ni to'ldiradi — haydovchi
sifatida Agrosotibda yetkazib berish xizmatini ko'rsatishga oid
qo'shimcha qoidalar.

## 1. Ro'yxatdan o'tish va tasdiqlash

Haydovchi sifatida ishlashni boshlash uchun shaxsiy va transport
vositasi hujjatlaringiz (`VehicleDocument`) admin tomonidan
tekshiriladi (`PENDING → VERIFIED/REJECTED`). Tasdiqlanmagan holatda
yangi topshiriqlar taklif qilinmaydi.

## 2. Onlayn holat va topshiriqlar

Faqat "mavjud" (`AVAILABLE`) holatda bo'lganingizda yangi topshiriq
takliflarini olasiz. Har bir taklif cheklangan vaqt ichida (30 soniya)
qabul yoki rad etilishi kerak — javob bermaslik avtomatik rad etish
sifatida hisoblanadi va topshiriq keyingi mos haydovchiga o'tadi.

## 3. Qabul qilish/rad etish

Topshiriqni qabul qilgandan so'ng uni asossiz bekor qilish tavsiya
etilmaydi — takroriy bekor qilishlar vaqtinchalik cheklov (cooldown) va
reyting pasayishiga olib kelishi mumkin (`DriverQualityService`).
Topshiriqni rad etish (`REJECT`) — normal holat, jarima qo'llanilmaydi,
lekin qabul qilingandan keyingi bekor qilish farqli baholanadi.

## 4. Transport vositasi sig'imi

Sizning transport vositangiz sig'imidan (`vehicle_weight_tier_
thresholds`) oshib ketadigan yukni tashishga majbur emassiz — tizim
buni oldindan tekshiradi, lekin haqiqiy yuk hajmi taklif ma'lumotlaridan
farq qilsa, buni darhol qo'llab-quvvatlash xizmatiga xabar bering.

## 5. Yetkazib berish jarayoni

Pickup (olib ketish) va delivery (yetkazib berish) bosqichlarida
holatni ilovada aniq belgilashingiz kerak. Yetkazib berish tasdiqlash
usuli (OTP kod, imzo yoki foto) buyurtma sozlamalariga qarab farq
qiladi.

## 6. To'lov (haq)

Yetkazib berish haqi masofa, og'irlik, transport turi, shoshilinchlik va
(agar faol bo'lsa) talab/taklif asosidagi dinamik narxlash bo'yicha
hisoblanadi. Narx siz topshiriqni birinchi marta qabul qilgan zahoti
"muzlatiladi" — keyingi narx o'zgarishlari sizning ushbu topshiriq
uchun haqingizga ta'sir qilmaydi. Yetkazib berish yakunlangandan so'ng
ulushingiz hamyoningizga tushadi (darhol — haydovchi daromadi escrow
orqali ushlab turilmaydi).

## 7. GPS va joylashuv

Faol yetkazib berish davomida joylashuvingiz kuzatiladi (buyer va admin
uchun) — bu xizmat ko'rsatish sifatini ta'minlash va xavfsizlik uchun
zarur. G'ayrioddiy harakat naqshlari (imkonsiz tezlik, soxta
harakatsizlik) avtomatik aniqlanishi mumkin.

## 8. Pul yechish

Mavjud balansingizdan pul yechish so'rovini yuborishingiz mumkin
(`/withdrawals`).

## 9. Xavfsizlik

Yetkazib berish davomida yo'l harakati qoidalariga rioya qilish sizning
javobgarligingiz. Platforma haydovchi va boshqa yo'l harakati
ishtirokchilarining xavfsizligi uchun javobgar emas, ammo shubhali
faoliyat (masalan, doimiy tezlik buzilishi) monitoring qilinadi.
