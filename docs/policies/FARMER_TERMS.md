<!--
LEGAL DISCLAIMER (remove only after real legal review): bu hujjat
dasturchi tomonidan tayyorlangan DRAFT — malakali yurist tomonidan ko'rib
chiqilmaguncha haqiqiy foydalanuvchilarga nisbatan qo'llanilmasin.
-->

# Agrosotib — Fermer (sotuvchi) qoidalari

**Amal qilish sanasi:** [to'ldiriladi] | **Versiya:** 1.0 (Phase 20 draft)

Ushbu hujjat `docs/policies/TERMS_OF_SERVICE.md`ni to'ldiradi — fermer
sifatida Agrosotibda mahsulot sotishga oid qo'shimcha qoidalar.

## 1. Ro'yxatdan o'tish va tasdiqlash

Fermer sifatida sotishni boshlash uchun biznes ma'lumotlaringiz
(biznes nomi, hujjatlar) admin tomonidan tekshiriladi
(`verification_status: PENDING → VERIFIED/REJECTED`). Tasdiqlanmagan
holatda mahsulotlaringiz `DRAFT` holatida qoladi va bozorda ko'rinmaydi.

## 2. Mahsulot joylashtirish

- Narx, miqdor, sifat darajasi (`QualityGrade`), kelib chiqish hududi va
  yaroqlilik muddatini to'g'ri ko'rsatishingiz shart.
- Mahsulot rasmi haqiqiy mahsulotni aks ettirishi kerak — chalg'ituvchi
  yoki noto'g'ri rasm moderatsiyadan o'tmaydi (`ProductModerationStatus`).
- Zaxira (`available_quantity`) haqiqiy mavjud miqdorga mos kelishi
  kerak — ortiqcha sotish (overselling) tizim tomonidan bloklanadi
  (`SELECT ... FOR UPDATE` orqali), lekin sizning javobgarligingiz —
  zaxirani o'z vaqtida yangilash.

## 3. Buyurtmani qabul qilish

Yangi buyurtma kelganda uni qabul qilish yoki rad etishingiz mumkin.
Qabul qilingan buyurtmani asossiz bekor qilish (masalan, mahsulot
mavjud emasligi sababli takroriy bekor qilishlar) hisobingiz reytingiga
salbiy ta'sir qilishi mumkin.

## 4. To'lov va komissiya

Xaridor to'lovi muvaffaqiyatli amalga oshirilgach, sizning ulushingiz
(mahsulot summasi minus platforma komissiyasi) hamyoningizning
"kutilayotgan" (pending) balansiga tushadi. Buyurtma yakunlangach
(yetkazib berish tasdiqlangach), bu mablag' "mavjud" (available)
balansga o'tadi va pul yechish uchun tayyor bo'ladi
(`docs/PAYMENTS.md`dagi escrow mexanizmiga qarang). Standart holatda bu
o'tish darhol amalga oshadi.

## 5. Komissiya stavkasi

Joriy komissiya stavkasi profilingizda ko'rsatiladi. Har bir buyurtma
uchun qo'llanilgan aniq stavka to'lov vaqtida "muzlatiladi" — keyinchalik
umumiy stavka o'zgarsa ham, allaqachon to'langan buyurtmalaringiz uchun
hisob-kitob o'zgarmaydi.

## 6. Pul yechish

Mavjud balansingizdan pul yechish so'rovini yuborishingiz mumkin
(`/withdrawals`). So'rovlar admin tomonidan ko'rib chiqiladi va
qayta ishlanadi. Minimal/maksimal yechish miqdori va kunlik limit
platforma sozlamalarida belgilanadi.

## 7. Nizolar

Xaridor buyurtma bo'yicha nizo ochsa (`Dispute`), sizning ulushingiz
(escrow orqali) nizo hal qilinguncha muzlatilishi mumkin. Admin
tekshiruvi asosida to'liq/qisman qaytarish yoki mablag'ni chiqarish
qarori qabul qilinadi.

## 8. Hujjatlar

Biznes hujjatlaringiz (`FarmerDocument`) muddati tugashidan oldin
yangilanishi kerak — muddati o'tgan hujjatlar admin tomonidan
kuzatiladi va sizga eslatma yuboriladi.
