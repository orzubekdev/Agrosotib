# Agrosotib — MVP Feature List

Maqsad: product-market fitni tekshirish uchun **eng kam, lekin to'liq ishlaydigan** funksionallik. Keraksiz feature MVP'ga qo'shilmaydi.

## In scope (MVP)

| # | Feature | Rol |
|---|---|---|
| 1 | Registration/Login (phone + OTP) | Hammasi |
| 2 | Farmer profile | Farmer |
| 3 | Buyer profile | Buyer |
| 4 | Driver profile (+ vehicle, hujjatlar) | Driver |
| 5 | Product creation (narx, miqdor, rasm, manzil) | Farmer |
| 6 | Product search + filter/sort | Buyer |
| 7 | Cart | Buyer |
| 8 | Order creation (checkout) | Buyer |
| 9 | Pickup delivery usuli | Buyer/Farmer |
| 10 | Farmer/Agrosotib driver delivery usuli | Buyer/Farmer/Driver |
| 11 | Driver online/offline toggle | Driver |
| 12 | Driver job notification (push) | Driver |
| 13 | Driver accept/reject | Driver |
| 14 | Delivery status (arrived/picked-up/in-transit/delivered) | Driver |
| 15 | Basic map (pickup/destination/farmer/driver ko'rsatish) | Buyer/Driver |
| 16 | Basic tracking (driver location) | Buyer |
| 17 | Rating (farmer, driver) | Buyer/Farmer |
| 18 | Admin dashboard (userlar, buyurtmalar, statistika) | Admin |
| 19 | Mock payment | Buyer |
| 20 | Commission calculation | System |

## Out of scope (MVP dan keyin)

- **AI**: demand prediction, price prediction, farmer/driver recommendation, route optimization, fraud detection, avtomatik kategoriyalash — real data yig'ilgandan keyin qo'shiladi
- **Real payment gateway** — MVP mock payment bilan ishlaydi, `PaymentProvider` interfeysi orqali keyin almashtiriladi
- **Automatic dynamic pricing** — statistika (`driver_acceptance_rate`, `reject_rate`) boshidanoq yig'iladi, lekin avtomatik narx o'zgarishi MVP'da yo'q
- **Ko'p tillilik (ru/en)** — MVP faqat o'zbek tilida, lekin i18n-ready arxitektura bilan
- **Murakkab chat** — MVP'da oddiy WebSocket text chat, media/voice keyinroq
- **Multi-farmer bitta order** — MVP'da bitta order = bitta farmer (`docs/database.md` eslatmasi)

## MVP muvaffaqiyat mezoni

`docs/prd.md` §8 ga qarang: yakunlangan buyurtmalar foizi, driver acceptance rate, GMV, retention.
