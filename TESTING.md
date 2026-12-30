# Sinov natijalari

## Yangi versiya (2026-12-30)
- `python manage.py test tests`: 47 ta test, SQLite va PostgreSQL 18 da o'tdi.
- Barcha rollarda sahifalar uchta tilda ochildi: 500-xato va tarjimasiz interfeys matni topilmadi.
- Haqiqiy brauzerda 360, 768 va 1280 px kenglikda sahifadan chiqib ketgan element topilmadi.
- Brauzerda to'liq o'tildi: test topshirish, yozma javobni baholash, natija, sertifikat.
- Sinalmagan: haqiqiy Telegram bot tokeni, haqiqiy Meta ilovasi, server.

# Avvalgi versiya sinovlari

## 1. Funksional sinovlar — `python manage.py test tests` → 12 ta test, hammasi o'tdi (barcha sahifalarni ochish, aralashtirish/tartiblash, o'qituvchi doirasi, X-Accel). Xuddi shu 12 ta test **PostgreSQL 16** da ham o'tdi
Login/yo'naltirish (3 rol), noto'g'ri parol, rollar ruxsatlari, qo'lda va avtomatik student yaratish (Excel+PDF, xeshlangan parol,
zaif parol rad etiladi), kurs/guruh, darslik, yozma (XSS tozalanadi)/video (Range 206)/PDF/Word darslar, xavfli fayl rad etilishi,
3 xil savol turi, ruxsatsiz testni boshlab bo'lmasligi, test ishlash va avtomatik hisob, matnli javobni baholash,
urinishlar limiti, ikki marta yuborish natijani buzmasligi, boshqa student natijasi/fayli yopiqligi, "ko'rgan"/"yakunlagan" alohida,
statistika, 6 hisobotning Excel va PDF eksporti, arxivlash tarixni saqlashi, CSRF.

## 2. Yuklama sinovi (`tests/load_test.py`) — 100 parallel student + 10 o'qituvchi fonida
Muhit: **1 CPU yadrosi** (generator ham shu yadroda), gunicorn 4 worker × 4 thread, SQLite WAL, real PBKDF2.

| Sinov | So'rovlar | Vaqt | Xatolar | Yaxlitlik |
|---|---|---|---|---|
| 100 user / 1 000 op | 1 395 (o'qituvchilar bilan) | 38.6 s | 0 | muammo yo'q |
| 100 user / 10 000 op | 11 355 | 251 s | 4 (klient 60 s timeout) | muammo yo'q |

10 000 lik sinov: o'rtacha 1.57 s, p50 1.25 s, p95 2.9 s, p99 6.7 s (kirishlarsiz). 1 000 urinish, 6 000 javob, 500 yakunlangan dars;
takroriy urinish raqami 0, raqam bo'shlig'i 0, takroriy progress 0, ball yig'indisi mos; serverda 0 ta 500-xato.

**Aniqlangan muammo:** 100 kishi bir vaqtda kirsa, har PBKDF2 tekshiruvi ~0.3 s CPU oladi → 1 yadroda 30–70 s navbat; 4 student
kirishdan keyingi birinchi so'rovida 60 s timeout oldi. Bu CPU cheklovi (server xatosi emas); alohida sahifalar 6–100 ms.
Yechim: ko'proq yadro/worker. Xavfsizlik uchun xeshlash kuchi pasaytirilmadi.

## 2b. SQLite va PostgreSQL taqqoslash (100 user / 3 000 op, tez xesh bilan — faqat baza farqi ko'rinadi)
| Baza | So'rovlar | Vaqt | p50 | p95 | Xatolar | Yaxlitlik |
|---|---|---|---|---|---|---|
| SQLite (WAL) | 3 320 | 49 s | 1.1 s | 2.5 s | 0 | muammo yo'q |
| PostgreSQL 16 | 3 630 | 83 s | 2.0 s | 4.9 s | 0 | muammo yo'q |

Sinov muhitida **bitta CPU yadrosi** bor edi: PostgreSQL, gunicorn va sinov generatori bir yadro uchun raqobatlashdi, shuning uchun bu yerda
SQLite tezroq chiqdi. Bu PostgreSQL sekinroq degani emas — ko'p yadroli serverda va ko'p bir vaqtdagi yozuvda uning afzalligi seziladi, lekin men buni o'lchamadim.

## 2c. nginx + gunicorn (haqiqiy nginx 1.24)
Tekshirildi: kirmagan odam `/media/` da login'ga yo'naltiriladi; ruxsatli student videoni to'liq oladi; `Range` → 206 (siljitish ishlaydi);
ruxsatsiz student 403; `/_protected_media/` ga tashqaridan to'g'ridan kirish 404; statik fayllar nginx'dan 200; login sahifasi 200.

## 3. Sinalmagan (halol qayd)
- Brauzer JS jsdom bilan qisman sinaldi: dars turiga qarab bo'limlar almashishi, muharrir matnining formaga o'tishi, test taymeri, javob hisoblagichi va vaqt tugaganda avtomatik yuborish. Haqiqiy brauzerda (boy muharrir tugmalari, rasm yuklash, video-progress, tasdiqlash oynalari) qo'lda tekshirilmadi.
- Katta video (yuzlab MB) yuklash va mobil qurilmalarda qo'lda ko'rish sinalmadi.
- Google Fonts internet talab qiladi; internetsiz tizim shriftiga tushadi.
