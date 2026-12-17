# Logistika LMS

Logistika o'quv markazi uchun LMS: Django + SQLite, server-side rendering (REST API yo'q).
Rollar: **Super Admin**, **O'qituvchi**, **Student**. Ochiq ro'yxatdan o'tish yo'q.

## Ishga tushirish
```bash
python -m venv venv && source venv/bin/activate      # Windows: venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py create_admin --username admin        # parol so'raladi (kamida 8 belgi)
python manage.py runserver
```
Brauzerda: http://127.0.0.1:8000 — Super Admin sifatida kiring, so'ng o'qituvchi va studentlar yarating.

## Landing sahifa
- `/` — ochiq Premium Logist landing sahifa.
- `/login/` — LMS platformasiga kirish.
- Super Admin panelidagi **Landing sahifa** menyusi orqali barcha matnlar, rasmlar, kurslar, ustozlar, bitiruvchilar fikri, hero slaydlar, galereya, FAQ, telefon va ijtimoiy havolalar tahrirlanadi.
- **Kurs arizalari** va **Obunachilar** bo'limlari landing formalaridan kelgan ma'lumotlarni ko'rsatadi.
- Landing Tailwind CSS'ni yangilash uchun: `npm install && npm run build:landing`.

Tartib: **Kurs → Guruh (kursni biriktirish) → Student → Darslik → Darslar → Test → Testga ruxsat**.

## Tuzilma
`accounts` (rollar, login, bildirishnoma, harakatlar tarixi) · `courses` (kurs, guruh) · `lessons` (darslik, dars, progress) ·
`quizzes` (test, savol, urinish) · `panel` (admin/o'qituvchi paneli, statistika, hisobotlar) · `portal` (student kabineti) ·
`landing` (ochiq landing sahifa, kurs arizalari, obunachilar) · `core` (fayl tekshiruvi, eksport).
TZ 13-bandidagi 19 ta model + `PlatformSetting` (platforma sozlamalari).

## Muhim dizayn qarorlari
- **"O'chirish" = arxivlash** (kurs, guruh, darslik, dars, test, savol): tarixiy natijalar va progress yo'qolmaydi (TZ 13-band). Student akkauntlari nofaol qilinadi.
- Dars holatlari alohida: **ochgan** (`started_at`), **ko'rgan** (`viewed_at`: video play yoki ~6 soniya sahifada bo'lish), **yakunlagan** (`completed_at`: faqat tugma).
- Parollar faqat PBKDF2 xeshi. Avtomatik yaratilgan parollar faqat natija sahifasida (sessiyada) ko'rinadi, "Tozalash" bilan o'chadi.
- `/media/` faqat tizimga kirganlarga beriladi; student faqat o'ziga ochiq kurs fayllarini oladi. Video `Range` (surish) qo'llab-quvvatlanadi.
- Fayl nazorati: kengaytma, hajm (video 500 MB, hujjat 25 MB, rasm 5 MB), ichki imzo. Yozma dars HTML'i `bleach` bilan tozalanadi.
- Test vaqti tugagach 120 soniya imtiyoz; undan keyingi javoblar hisobga olinmaydi.
- Login: 8 ta xato urinishdan keyin 10 daqiqa blok.

## Qo'shimcha imkoniyatlar
- Test sozlamalari: savollar va variantlarni **aralashtirish** (har bir urinish uchun barqaror tartib), savollarni ↑↓ bilan tartiblash.
- **O'qituvchi ko'rinish doirasi**: Sozlamalarda yoqilsa, o'qituvchi faqat o'z guruhlari (Super Admin belgilaydi) va o'zi yaratgan studentlarni ko'radi. Standart holatda o'chiq — TZ bo'yicha o'qituvchi hamma narsani ko'radi.
- **PostgreSQL**: `LMS_DB_ENGINE=postgres` (qarang `DEPLOY.md`).
- **nginx + gunicorn** joylashtirish, tez video uzatish (`X-Accel-Redirect`), zaxira skripti: `DEPLOY.md`, `deploy/`.

## Production
`LMS_DEBUG=0 LMS_SECRET_KEY=... LMS_ALLOWED_HOSTS=domen.uz LMS_CSRF_ORIGINS=https://domen.uz gunicorn lms.wsgi --workers 4 --threads 4`
To'liq yo'riqnoma: `DEPLOY.md`.
SQLite WAL rejimida; 100 parallel foydalanuvchi sinovdan o'tdi (`TESTING.md`). Katta yuklama uchun PostgreSQL tavsiya etiladi.
