<!--
LEGAL DISCLAIMER (remove only after real legal review): bu hujjat
dasturchi tomonidan tayyorlangan DRAFT — malakali yurist tomonidan ko'rib
chiqilmaguncha haqiqiy foydalanuvchilarga nisbatan qo'llanilmasin.
-->

# Agrosotib — Qaytarish va bekor qilish siyosati

**Amal qilish sanasi:** [to'ldiriladi] | **Versiya:** 1.0 (Phase 20 draft)

Texnik amalga oshirilishi: `docs/PAYMENTS.md`, `docs/database.md` §13/§21.

## 1. Buyurtmani bekor qilish

| Kim bekor qiladi | Qachon mumkin | Natija |
|---|---|---|
| Xaridor | Fermer buyurtmani qabul qilmasdan oldin, yoki haydovchi topilmagan holatda | To'liq avtomatik qaytarish |
| Fermer | Yetkazib berish boshlanmasdan oldin | To'liq avtomatik qaytarish |
| Haydovchi | Topshiriqni rad etganda (bekor qilish emas) | Buyurtmaga ta'sir qilmaydi — keyingi haydovchiga o'tadi |
| Tizim | Qidiruv butunlay muvaffaqiyatsiz bo'lganda (haydovchi topilmadi) | Xaridor qayta urinish yoki bekor qilishni tanlaydi |

Yetkazib berish boshlangandan (pickup) keyin oddiy bekor qilish
mumkin emas — bunday holatda nizo (`dispute`) ochish kerak.

## 2. Qaytarish turlari

- **To'liq qaytarish**: to'liq to'lov summasi qaytariladi (masalan,
  mahsulot butunlay yetkazilmagan yoki noto'g'ri bo'lsa).
- **Qisman qaytarish**: buyurtmaning bir qismi uchun (masalan, ba'zi
  mahsulotlar sifatsiz bo'lsa).

## 3. Qaytarish jarayoni

1. Xaridor qaytarish so'rovini yuboradi (sabab bilan) —
   `POST /buyer/orders/{id}/refund-request`.
2. Admin so'rovni ko'rib chiqadi (tasdiqlash/rad etish).
3. Tasdiqlangan so'rov to'lov provayderi orqali qayta ishlanadi.
4. Agar buyurtma hali yakunlanmagan bo'lsa (`COMPLETED` emas), fermerning
   escrow'dagi tegishli ulushi ham mutanosib ravishda qaytariladi. Agar
   buyurtma allaqachon yakunlangan bo'lsa (fermer puli allaqachon
   "mavjud" balansga o'tgan bo'lsa), bu holat platforma tomonidan
   qoplanadi — fermerdan qaytarib olinmaydi (bu qonuniy jihatdan murakkab
   "undirib olish" jarayonini talab qiladi va hozircha qo'llab-
   quvvatlanmaydi).

## 4. Qaytarish muddati

Tasdiqlangan qaytarish so'rovi odatda bir necha ish kuni ichida to'lov
provayderi orqali amalga oshiriladi (aniq muddat provayderga bog'liq).

## 5. Nizolar (Dispute)

Agar xaridor va fermer/haydovchi o'rtasida kelishmovchilik bo'lsa
(masalan, mahsulot yetib kelmadi, deb da'vo qilinsa, lekin fermer buni
rad etsa), xaridor rasmiy nizo ochishi mumkin
(`POST /buyer/orders/{id}/disputes`). Bu buyurtmaning escrow'dagi
mablag'ini muzlatadi. Admin dalillarni (buyurtma tarixi, xabarlar,
yetkazib berish holati) ko'rib chiqib, quyidagi qarorlardan birini
qabul qiladi:

- **To'liq qaytarish** — xaridorga to'liq pul qaytariladi.
- **Qisman qaytarish** — xaridorga qisman pul qaytariladi.
- **Mablag'ni chiqarish** — fermer/haydovchi foydasiga, escrow ochiladi.
- **Rad etish** — nizo asossiz deb topiladi, escrow oddiy holatga
  qaytadi.

## 6. Haydovchi haqi

Haydovchi haqi buyurtma bekor qilinganda (yetkazib berish boshlanmasdan
oldin) hisoblanmaydi. Agar haydovchi allaqachon yo'lda bo'lsa va
buyurtma bekor qilinsa, bekor qilish haqi (cancellation fee) siyosati
hozircha aniq belgilanmagan — bu kelajakdagi versiyada aniqlashtiriladi.

## 7. Bog'lanish

Qaytarish bilan bog'liq savollar uchun qo'llab-quvvatlash xizmatiga
murojaat qiling (`docs/policies/FAQ.md`).
