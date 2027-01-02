# Serverga joylashtirish (Ubuntu 22.04/24.04, nginx + gunicorn)

Quyidagi konfiguratsiya haqiqiy nginx 1.24 + gunicorn bilan sinalgan (video siljitish, ruxsat tekshiruvi, statik fayllar).

## 1. Tayyorgarlik
```bash
sudo apt install -y python3-venv nginx sqlite3 fonts-dejavu-core certbot python3-certbot-nginx
sudo useradd -r -m -d /srv/lms -s /bin/bash lms
sudo -u lms mkdir -p /srv/lms/app /srv/lms/backups
# loyiha fayllarini /srv/lms/app ga joylang (zip'ni oching)
sudo -u lms python3 -m venv /srv/lms/venv
sudo -u lms /srv/lms/venv/bin/pip install -r /srv/lms/app/requirements.txt      # PostgreSQL uchun requirements-postgres.txt
```

## 2. Sozlamalar
```bash
sudo -u lms cp /srv/lms/app/deploy/env.example /srv/lms/app/.env && sudo chmod 600 /srv/lms/app/.env
sudo -u lms nano /srv/lms/app/.env        # SECRET_KEY, domen va (kerak bo'lsa) baza ma'lumotlarini kiriting
cd /srv/lms/app
sudo -u lms bash -c 'set -a; source .env; set +a; /srv/lms/venv/bin/python manage.py migrate'
sudo -u lms bash -c 'set -a; source .env; set +a; /srv/lms/venv/bin/python manage.py collectstatic --noinput'
sudo -u lms bash -c 'set -a; source .env; set +a; /srv/lms/venv/bin/python manage.py seed_demo_platform'   # bosh filial va fanlar
sudo -u lms bash -c 'set -a; source .env; set +a; /srv/lms/venv/bin/python manage.py create_admin --username admin'
```

## 3. Xizmatlar (Sayt + Telegram Bot) va nginx
```bash
sudo cp deploy/lms.service /etc/systemd/system/
sudo cp deploy/lms-bot.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now lms lms-bot
sudo cp deploy/nginx.conf /etc/nginx/sites-available/lms          # server_name ni o'zgartiring
sudo ln -s /etc/nginx/sites-available/lms /etc/nginx/sites-enabled/ && sudo nginx -t && sudo systemctl reload nginx
sudo certbot --nginx -d lms.example.uz                              # HTTPS
```
Tekshirish:
- Sayt: `curl -I https://lms.example.uz/login/` → `200`. Kirmagan holda `/media/...` → login'ga yo'naltiradi.
- Holat: `sudo systemctl status lms lms-bot` → ikkalasi ham `active (running)`.

## 4. Zaxira
```bash
sudo crontab -u lms -e      →   15 3 * * *  /srv/lms/app/deploy/backup.sh
```
Skript SQLite'ni WAL bilan xavfsiz nusxalaydi (yoki `pg_dump`), `media/` ni arxivlaydi va 14 kundan eskilarini o'chiradi.
Tiklashni **bir marta sinab ko'ring** (alohida mashinada).

## 5. Yangilash
Avval zaxira oling: `sudo -u lms /srv/lms/app/deploy/backup.sh`. `.env`, `media/` va bazani almashtirmang.
```bash
cd /srv/lms/app && sudo -u lms git pull   # yoki yangi fayllarni nusxalang
sudo -u lms bash -c 'set -a; source .env; set +a; /srv/lms/venv/bin/python manage.py migrate && /srv/lms/venv/bin/python manage.py collectstatic --noinput'
sudo systemctl restart lms lms-bot
```

## SQLite yoki PostgreSQL?
- **SQLite (standart)** — bir serverdagi ~100 parallel foydalanuvchiga yetarli; sinalgan. Eng oddiy zaxira va ishga tushirish.
- **PostgreSQL** — bir vaqtda ko'p yozuv (yuzlab student testni birdan topshirsa), bir nechta server yoki ko'proq CPU bo'lsa tanlang.
  `.env` ga `LMS_DB_ENGINE=postgres` va ulanish ma'lumotlarini qo'shing. Mavjud SQLite ma'lumotlarini ko'chirish:
  `python manage.py dumpdata --natural-foreign --natural-primary -e contenttypes -e auth.permission > data.json`, so'ng yangi bazada `migrate` va `loaddata data.json`.
  Sinov: PostgreSQL 18 da barcha 47 ta test o'tdi.

## Shared cache (bir nechta gunicorn worker)
- Bir nechta worker ishlatilsa, login blokirovkasi barcha workerlar uchun umumiy bo'lishi kerak.
- Redis o'rnating va `.env` ga `LMS_CACHE_URL=redis://127.0.0.1:6379/0` qo'shing.
- Redis ishlamasa, tizim o'zining local cache'iga qaytadi; productionda Redis ishlayotganini tekshiring.
- Redis autentifikatsiyasi yoki remote host uchun URL'ga `redis://user:password@host:port/db` yozing.

## Sayt va bot bitta bazada
`lms.service` ham, `lms-bot.service` ham bitta `.env` faylini o'qiydi, shuning uchun ikkalasi doim bir xil bazaga ulanadi.
Bot tokenini panelda (**Telegram bot** sahifasi) yoki `.env` faylida kiriting. Botning faqat bitta nusxasi ishlasin.

### Eslatmalar va ommaviy xabar
To'lov va dars eslatmalari hamda ommaviy xabar `lms-bot` xizmati ichida ishlaydi, alohida cron kerak emas.
Eslatmalar boshida o'chiq: panel → **Telegram bot** → **Avtomatik eslatmalar**. Bot to'xtab qolsa, xabarlar navbatda kutadi.

## Saytni ochishdan oldin
Panel → **Sayt kontenti** → **Ochishdan oldin** sahifasi namuna raqam, ustoz, fikr, sinov akkauntlari va kiritilmagan filial
joylashuvlarini ko'rsatadi. So'ng `https://domen/sitemap.xml` manzilini Google Search Console'ga qo'shing.

## Instagram va tashqi vebhuklar
- Panel → **Instagram va vebhuklar** sahifasida manzil va tekshiruv kaliti ko'rsatiladi. Meta uchun sayt HTTPS'da ochiq bo'lishi shart.
- Paneldagi **Sayt manzili** maydonini to'ldiring: bot va QR kodlar shu manzildan foydalanadi.

## Xavfsizlik ro'yxati
- `LMS_DEBUG=0`, uzun tasodifiy `LMS_SECRET_KEY`, `LMS_ALLOWED_HOSTS` aniq domen.
- `.env` va `db.sqlite3` faqat `lms` foydalanuvchisi o'qiy oladigan bo'lsin (`chmod 600`).
- `/media/` ni nginx'da **to'g'ridan-to'g'ri** ochmang — faqat `internal` joylashuv (konfigda shunday).
- Firewall: faqat 80/443 va SSH.
