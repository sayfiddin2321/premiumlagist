"""Botdan chiqadigan rejali xabarlar: to'lov va dars eslatmalari, ommaviy xabar.

Hammasi BotMessage navbatidan o'tadi. Bot jarayonidagi alohida oqim (run_telegram_bot) tick() ni har bir necha soniyada
chaqiradi, shuning uchun uzoq yuborish suhbatni to'xtatib qo'ymaydi.
"""
import calendar
import html
import logging
import time as clock
from collections import defaultdict
from datetime import datetime, time, timedelta

import requests
from django.db import transaction
from django.db.models import F, Q
from django.utils import timezone

from core.i18n import tr
from core.i18n import translate as _
from core.schedule import parse_schedule
from core.telegram import get_telegram_config

logger = logging.getLogger(__name__)

PER_SECOND = 20          # Telegram chegarasi soniyasiga ~30 ta turli suhbat
BATCH = 200              # bir aylanishda ko'pi bilan
MAX_ATTEMPTS = 5
QUIET_FROM = 21          # kechki soat 21:00 dan keyin to'lov eslatmasi yuborilmaydi


# ------------------------------------------------------------------ yuborish
class Result:
    def __init__(self, status, error="", retry_after=0):
        self.status, self.error, self.retry_after = status, error[:200], retry_after


def telegram_send(token, chat_id, text):
    """Bitta xabar. Yetib borgan-bormagani noma'lum bo'lsa (javob kelmasa) qayta yuborilmaydi: takror xabar ketmasin."""
    try:
        resp = requests.post(f"https://api.telegram.org/bot{token}/sendMessage", timeout=(5, 15), json={
            "chat_id": chat_id, "text": text[:4096], "parse_mode": "HTML", "disable_web_page_preview": True})
    except requests.ConnectionError:
        return Result("retry", "Telegram serveriga ulanib bo'lmadi.", 30)
    except requests.RequestException:
        return Result("failed", "Telegram javob bermadi, xabar yetgani noma'lum.")
    if resp.ok:
        return Result("sent")
    try:
        data = resp.json()
    except ValueError:
        data = {}
    desc = str(data.get("description") or resp.status_code)
    if resp.status_code == 429:
        return Result("retry", desc, int((data.get("parameters") or {}).get("retry_after") or 5))
    if resp.status_code >= 500:
        return Result("retry", desc, 10)
    if resp.status_code == 403 or "chat not found" in desc.lower():
        return Result("blocked", desc)
    return Result("failed", desc)


def deliver(send=None, *, limit=BATCH, sleep=clock.sleep):
    """Navbatdagi xabarlarni yuboradi. Yuborilganlar sonini va keyingi urinishgacha kutish soniyasini qaytaradi."""
    from crm.models import BotMessage, BotUser
    if send is None:
        token = get_telegram_config()[0]
        if not token:
            return 0, 0

        def send(chat_id, text):
            return telegram_send(token, chat_id, text)
    now = timezone.now()
    queue = BotMessage.objects.filter(status=BotMessage.QUEUED)
    queue.filter(expires_at__lt=now).update(status=BotMessage.SKIPPED, error="Vaqti o'tib ketgan", updated_at=now)
    # Yuborish paytida jarayon to'xtab qolgan bo'lsa, xabar ketgan bo'lishi mumkin: takrorlanmaydi.
    BotMessage.objects.filter(status=BotMessage.SENDING, updated_at__lt=now - timedelta(minutes=5)).update(
        status=BotMessage.FAILED, error="Bot to'xtab qolgan, xabar yetgani noma'lum", updated_at=now)
    sent = 0
    # Eslatmalar ommaviy xabardan oldin ketadi
    ids = list(queue.order_by(F("broadcast_id").asc(nulls_first=True), "id").values_list("pk", flat=True)[:limit])
    for pk in ids:
        claimed = BotMessage.objects.filter(pk=pk, status=BotMessage.QUEUED).update(
            status=BotMessage.SENDING, attempts=F("attempts") + 1, updated_at=timezone.now())
        if not claimed:  # shu orada bekor qilingan
            continue
        m = BotMessage.objects.get(pk=pk)
        res = send(m.chat_id, m.text)
        retry = res.status == "retry" and m.attempts < MAX_ATTEMPTS
        status = BotMessage.QUEUED if retry else BotMessage.FAILED if res.status == "retry" else res.status
        BotMessage.objects.filter(pk=pk).update(status=status, error=res.error, updated_at=timezone.now())
        if res.status == "blocked":
            BotUser.objects.filter(chat_id=m.chat_id).update(is_blocked=True)
        if res.status == "retry":
            return sent, res.retry_after
        sent += res.status == "sent"
        sleep(1 / PER_SECOND)
    return sent, 0


def enqueue(rows):
    """rows: [{chat_id, kind, text, dedupe_key, ...}]. Oldin qo'yilgan kalitlar qayta qo'shilmaydi."""
    from crm.models import BotMessage
    rows = list(rows)
    have = set()
    for i in range(0, len(rows), 500):
        have |= set(BotMessage.objects.filter(dedupe_key__in=[r["dedupe_key"] for r in rows[i:i + 500]])
                    .values_list("dedupe_key", flat=True))
    new = [BotMessage(**r) for r in rows if r["dedupe_key"] not in have]
    BotMessage.objects.bulk_create(new, ignore_conflicts=True, batch_size=500)
    return len(new)


def _muted():
    """Botni bloklagan yoki /stop bosgan suhbatlar."""
    from crm.models import BotUser
    return set(BotUser.objects.filter(Q(is_blocked=True) | Q(is_muted=True)).values_list("chat_id", flat=True))


# ------------------------------------------------------------------ to'lov eslatmasi
def reminder_days(text):
    return sorted({int(x) for x in text.replace(";", ",").replace(" ", ",").split(",") if x.isdigit() and 1 <= int(x) <= 31})


def payment_text(rows, lang):
    def money(v):
        return f"{v:,}".replace(",", " ")
    student, total = rows[0]["student"], sum(r["debt"] for r in rows)
    som = _("so'm", lang)
    lines = [_("👋 Assalomu alaykum, <b>{name}</b>!", lang, name=html.escape(student.display_name)), "",
             _("Shu oy uchun to'lovingiz to'liq emas. Qoldiq: <b>{sum} so'm</b>.", lang, sum=money(total))]
    if len(rows) > 1:
        lines += [f"• {html.escape(r['group'].name)}: {money(r['debt'])} {som}" for r in rows]
    lines += ["", _("To'lagan bo'lsangiz, administratorga ayting.", lang)]
    return "\n".join(lines)


def payment_reminders(cfg, now):
    """Belgilangan kunlarda qarzi bor o'quvchilarga bittadan xabar."""
    days = reminder_days(cfg.payment_reminder_days)
    last = calendar.monthrange(now.year, now.month)[1]
    if not cfg.payment_reminder_on or now.day not in {min(d, last) for d in days}:
        return 0
    if not cfg.reminder_hour <= now.hour < QUIET_FROM:
        return 0
    from crm.services import debtors, month_bounds
    start, end = month_bounds(None)[:2]
    muted, per = _muted(), defaultdict(list)
    for r in debtors(start, end):
        u = r["student"]
        if not r["gone"] and u.telegram_id and u.telegram_id not in muted:
            per[u.pk].append(r)
    tz = timezone.get_current_timezone()
    return enqueue({
        "chat_id": rows[0]["student"].telegram_id, "kind": "payment", "text": payment_text(rows, rows[0]["student"].language),
        "dedupe_key": f"pay:{uid}:{now:%Y-%m-%d}",
        "expires_at": datetime.combine(now.date(), time(QUIET_FROM), tzinfo=tz)} for uid, rows in per.items())


# ------------------------------------------------------------------ dars eslatmasi
def lesson_reminders(cfg, now):
    if not cfg.lesson_reminder_on:
        return 0
    from courses.models import Group, GroupStudent
    tz = timezone.get_current_timezone()
    due = {}
    for g in Group.objects.filter(is_archived=False).exclude(schedule_text="").select_related("branch"):
        for weekday, at in parse_schedule(g.schedule_text):
            # Yarim tundan keyingi dars eslatmasi bir kun oldin tushishi mumkin, shuning uchun ertangi kun ham qaraladi
            for day in (now.date(), now.date() + timedelta(days=1)):
                start = datetime.combine(day, at, tzinfo=tz)
                if day.weekday() == weekday and start - timedelta(minutes=cfg.lesson_reminder_minutes) <= now < start:
                    due[g.pk] = (g, start)
    if not due:
        return 0
    muted, rows = _muted(), []
    for m in GroupStudent.objects.filter(group_id__in=due, student__is_active=True, student__telegram_id__isnull=False
                                         ).select_related("student"):
        u = m.student
        if u.telegram_id in muted:
            continue
        g, start = due[m.group_id]
        lines = [_("⏰ <b>Bugun darsingiz bor</b>", u.language) if start.date() == now.date()
                 else _("⏰ <b>Ertaga darsingiz bor</b>", u.language), "",
                 f"👥 {html.escape(g.name)}", f"🕒 {start:%H:%M}"]
        if g.branch_id:
            lines.append(f"📍 {html.escape(tr(g.branch.name, u.language))}"
                         + (f", {html.escape(tr(g.branch.address, u.language))}" if g.branch.address else ""))
        rows.append({"chat_id": u.telegram_id, "kind": "lesson", "text": "\n".join(lines), "expires_at": start,
                     "dedupe_key": f"les:{g.pk}:{u.pk}:{start:%Y-%m-%dT%H:%M}"})
    return enqueue(rows)


# ------------------------------------------------------------------ ommaviy xabar
def broadcast_chats(b):
    """Xabar oladigan suhbatlar ro'yxati (takrorsiz, /stop bosgan va bloklaganlarsiz)."""
    from accounts.models import User
    from crm.models import BotUser
    from landing.models import LandingLead
    bound = User.objects.filter(role=User.ROLE_STUDENT, is_active=True, telegram_id__isnull=False)
    if b.audience in ("students", "debtors"):
        if b.branch_id:
            bound = bound.filter(branch_id=b.branch_id)
        if b.group_id:
            bound = bound.filter(group_memberships__group_id=b.group_id)
        chats = set(bound.values_list("telegram_id", flat=True))
        if b.audience == "debtors":
            from crm.services import debtors, month_bounds
            start, end = month_bounds(None)[:2]
            chats &= {r["student"].telegram_id for r in debtors(start, end, group_id=b.group_id) if not r["gone"]}
    elif b.audience == "leads":
        leads = LandingLead.objects.filter(telegram_chat_id__isnull=False)
        if b.branch_id:
            leads = leads.filter(branch_id=b.branch_id)
        chats = {int(x) for x in leads.values_list("telegram_chat_id", flat=True) if str(x).lstrip("-").isdigit()}
        chats -= set(User.objects.filter(telegram_id__isnull=False).values_list("telegram_id", flat=True))
    else:
        chats = set(BotUser.objects.values_list("chat_id", flat=True)) | set(bound.values_list("telegram_id", flat=True))
    return sorted(chats - _muted())


def broadcast_text(b, lang="uz"):
    return f"{html.escape(b.text, quote=False)}\n\n<i>{_('Xabarlarni o‘chirish: /stop', lang)}</i>"


def start_broadcast(b):
    """Qoralamani navbatga qo'yadi. Ikki marta bosilsa ham bir marta ishlaydi. Qabul qiluvchilar sonini qaytaradi."""
    from crm.models import Broadcast, BotUser
    with transaction.atomic():
        if not Broadcast.objects.filter(pk=b.pk, status=Broadcast.DRAFT).update(status=Broadcast.QUEUED, queued_at=timezone.now()):
            return 0
        langs = dict(BotUser.objects.values_list("chat_id", "language"))
        return enqueue({"chat_id": c, "kind": "broadcast", "broadcast": b, "text": broadcast_text(b, langs.get(c, "uz")),
                        "dedupe_key": f"bc:{b.pk}:{c}"} for c in broadcast_chats(b))


def cancel_broadcast(b):
    """Hali ketmagan xabarlarni to'xtatadi."""
    from crm.models import BotMessage, Broadcast
    n = BotMessage.objects.filter(broadcast=b, status=BotMessage.QUEUED).update(
        status=BotMessage.SKIPPED, error="Admin to'xtatdi", updated_at=timezone.now())
    if n:
        Broadcast.objects.filter(pk=b.pk).update(status=Broadcast.CANCELLED)
    return n


# ------------------------------------------------------------------ bir aylanish
def tick(send=None, now=None, **kw):
    """Vaqti kelgan eslatmalarni navbatga qo'yadi va navbatni yuboradi. Keyingi aylanishgacha kutish soniyasini qaytaradi."""
    from accounts.models import PlatformSetting
    cfg, now = PlatformSetting.get(), timezone.localtime(now)
    for job in (payment_reminders, lesson_reminders):
        try:
            job(cfg, now)
        except Exception:
            logger.exception("Eslatma tayyorlashda xato: %s", job.__name__)
    return deliver(send, **kw)[1]


def worker(stop):
    """Bot jarayonidagi yuboruvchi oqim."""
    from django.db import close_old_connections, connection
    try:
        while not stop.is_set():
            wait = 5
            try:
                close_old_connections()
                wait = max(5, tick())
            except Exception:
                logger.exception("Xabar navbatida xato")
            stop.wait(wait)
    finally:
        connection.close()
