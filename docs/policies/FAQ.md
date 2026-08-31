# Agrosotib — Tez-tez so'raladigan savollar (FAQ)

## Xaridor uchun

**Qanday ro'yxatdan o'taman?** Telefon raqamingizni kiriting, SMS orqali
kelgan kodni tasdiqlang, keyin "Xaridor" rolini tanlang va biznes
ma'lumotlaringizni (kompaniya nomi, biznes turi) to'ldiring.

**To'lov qanday amalga oshiriladi?** Buyurtma yaratilgach, to'lov
sahifasiga yo'naltirilasiz. To'lov muvaffaqiyatli bo'lgach, buyurtmangiz
fermerga tasdiqlash uchun yuboriladi.

**Buyurtmamni qanday kuzataman?** Buyurtma tafsiloti sahifasida real
vaqtda holat (tasdiqlandi → tayyorlanmoqda → yetkazilmoqda → yakunlandi)
va haydovchi joylashuvini ko'rasiz.

**Mahsulot sifatidan norozi bo'lsam nima qilaman?** Qaytarish so'rovi
yuboring (`docs/policies/REFUND_POLICY.md`) yoki jiddiy kelishmovchilik
bo'lsa, nizo (dispute) oching.

**Doimiy buyurtma berish mumkinmi?** Ha, "Doimiy buyurtma" (recurring
order) arxitekturasi mavjud — hozircha qo'lda qayta faollashtirish
talab qilinadi, avtomatik takrorlash keyingi versiyada qo'shiladi.

## Fermer uchun

**Qanday tasdiqlanaman?** Ro'yxatdan o'tgach, biznes hujjatlaringizni
yuklang. Admin ularni ko'rib chiqib, hisobingizni tasdiqlaydi
(odatda bir necha ish kuni ichida).

**Pulimni qachon olaman?** To'lov qabul qilingandan so'ng mablag'
"kutilayotgan" balansga tushadi; buyurtma yetkazib berilib
yakunlangandan so'ng "mavjud" balansga o'tadi va pul yechishga tayyor
bo'ladi.

**Komissiya qancha?** Joriy stavka profilingizda ko'rsatiladi — batafsil
`docs/policies/FARMER_TERMS.md` §5.

**Zaxira tugab qolsa nima bo'ladi?** Mahsulot avtomatik "tugagan"
(`OUT_OF_STOCK`) holatiga o'tadi va bozorda ko'rinmay qoladi — zaxirani
yangilaganingizda avtomatik qayta faollashadi.

## Haydovchi uchun

**Qanday topshiriq olaman?** Onlayn holatga o'ting — sizga mos
(masofa/sig'im/reyting bo'yicha) topshiriqlar avtomatik taklif
qilinadi.

**Rad etsam jarima bo'ladimi?** Yo'q, topshiriqni rad etish normal
holat. Ammo **qabul qilgandan keyin** bekor qilish takroriy bo'lsa,
vaqtinchalik cheklov qo'llanilishi mumkin.

**Daromadimni qachon ko'raman?** Topshiriqni qabul qilishdan oldin
taxminiy haqni, yetkazib berish yakunlangandan so'ng esa aniq summani
ko'rasiz.

**GPS kuzatuvi doim yoqilganmi?** Yo'q — faqat faol yetkazib berish
davomida joylashuvingiz kuzatiladi.

## Umumiy

**Ma'lumotlarim xavfsizmi?** Ha — batafsil `docs/policies/PRIVACY_
POLICY.md`. Parollar (faqat admin hisoblari uchun) shifrlangan holda
saqlanadi; oddiy foydalanuvchilarda parol umuman yo'q (faqat OTP).

**Qo'llab-quvvatlash bilan qanday bog'lanaman?** Ilova ichidagi "Yordam"
bo'limi orqali murojaat yarating — sizning so'rovingiz qo'llab-
quvvatlash jamoasiga yuboriladi va javob chatda ko'rinadi.

**Hisobimni o'chirishni xohlayman.** Sozlamalar → Hisobni o'chirish
orqali so'rov yuboring. So'rov admin tomonidan ko'rib chiqiladi
(`docs/policies/PRIVACY_POLICY.md` §7).
