# Premium Logist: oʻquv markazi platformasi

Bitta tizimda: ochiq sayt, LMS (darslar, testlar, natijalar), CRM (lidlar, toʻlovlar, xarajatlar, filiallar) va Telegram bot.
Django, server tomonda chiziladigan sahifalar, SQLite yoki PostgreSQL. Interfeys oʻzbek (yangi lotin), rus va ingliz tillarida.

## Ishga tushirish
```bash
python -m venv venv && source venv/bin/activate      # Windows: venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo_platform                  # bosh filial va fanlar roʻyxati
python manage.py create_admin --username admin       # parol soʻraladi
python manage.py runserver
```
Brauzerda http://127.0.0.1:8000 manzilini oching.

Namuna maʼlumotlar bilan koʻrish uchun (faqat alohida sinov bazasida va `LMS_DEBUG=1` holatida): `python manage.py seed_demo_platform --demo`.

## Rollar
| Rol | Nimani boshqaradi |
|---|---|
| Super Admin | Barcha filial, toʻlov, xarajat, foyda, lid, kurs, xodim, sayt va bot |
| Filial admini | Faqat oʻz filiali: oʻquvchi, guruh, lid, toʻlov, xarajat |
| Oʻqituvchi | Guruhlari, darsliklar, testlar, davomat, natijalar |
| Oʻquvchi | Kurslari, testlari, natijalari, sertifikatlari |

## Boʻlimlar
- **Lidlar:** sayt formasi, tahrirlanadigan lid formalar (`/f/<nom>/`, QR kod bilan), Instagram Lead Ads, tashqi vebhuk, Telegram bot, qoʻlda kiritish.
- **Yakuniy imtihon:** testdan oʻtgan oʻquvchiga yopiq Telegram guruh havolasi beriladi. Har oʻquvchiga 2 martagacha, bitta odamga moʻljallangan.
- **Yoʻriqnoma:** paneldagi «Yoʻriqnoma» sahifasida har boʻlim qadamma-qadam tushuntirilgan.
- **Tarjimalar:** interfeys matnlari `core/locales/{uz,ru,en}.json` faylida, kurs va sayt matnlari paneldagi «Tarjimalar» sahifasida.

## Tuzilma
`accounts` rollar va kirish · `crm` filial, moliya, lid formalar, vebhuklar · `courses` kurs, guruh · `lessons` darslik, dars ·
`quizzes` test, natija, guruh havolalari · `panel` xodimlar paneli · `portal` oʻquvchi kabineti · `landing` ochiq sayt · `core` til, ikonka, bot, eksport.

Dizayn: `static/css/app.css` ichki panel (iOS uslubi), `static/css/site.css` ochiq sayt. Animatsiyalar: `static/js/site.js` (GSAP va Lenis `static/vendor/` ichida, internetdan yuklanmaydi). Yigʻish (npm) kerak emas.
Rasmlar manbasi va litsenziyasi: `static/img/photo/CREDITS.md`.

**Alifbo:** oʻzbekcha matnlar 2026-yilgi yangi yozuvda (ö ğ ş ç) koʻrsatiladi. Eski yozuvga qaytish: `.env` ichida `LMS_UZ_ALPHABET=1995`. Bazadagi matnlar oʻzgarmaydi, faqat ekrandagi yozuv almashadi.

## Tekshirish
```bash
python manage.py test tests
python manage.py i18n_check      # tarjimasiz qolgan matnlarni topadi
```

## Muhim qoidalar
- «Oʻchirish» arxivlashni bildiradi: natijalar tarixi yoʻqolmaydi.
- Parollar faqat xesh holida saqlanadi. 8 ta xato urinishdan keyin kirish 10 daqiqa yopiladi.
- `/media/` fayllari ruxsatga qarab beriladi.

Serverga joylashtirish: `DEPLOY.md`. Sinovlar: `TESTING.md`.
