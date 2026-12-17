"""Interactive Telegram Bot logic for Logistics LMS.

Supports:
- Regular users: /start, viewing active courses, interactive 'Kursga yozilish'
  enrollment flow (course -> full name -> phone/contact -> LandingLead in DB +
  Super Admin panel notification + Super Admin Telegram alert), contact info.
- Super Admin: /myid (shows Telegram Chat ID), /stats (live LMS summary & leads).

Uses pure `requests` against Telegram Bot HTTP API — zero extra dependencies.
"""
import html
import logging
import re

import requests
from django.urls import reverse

from core.telegram import format_lead_message, get_telegram_config

logger = logging.getLogger(__name__)

BTN_COURSES = "📚 Kurslar"
BTN_ENROLL = "📝 Kursga yozilish"
BTN_CONTACT = "📞 Aloqa"
BTN_CANCEL = "❌ Bekor qilish"
BTN_SHARE_PHONE = "📞 Telefon raqamni yuborish"


def _normalize_phone(raw: str) -> str | None:
    digits = re.sub(r"\D", "", (raw or "").strip())
    if len(digits) == 9:
        digits = "998" + digits
    if len(digits) != 12 or not digits.startswith("998"):
        return None
    return f"+{digits[:3]} {digits[3:5]} {digits[5:8]} {digits[8:10]} {digits[10:12]}"


def main_keyboard() -> dict:
    return {
        "keyboard": [
            [{"text": BTN_ENROLL}, {"text": BTN_COURSES}],
            [{"text": BTN_CONTACT}],
        ],
        "resize_keyboard": True,
    }


def cancel_keyboard() -> dict:
    return {
        "keyboard": [[{"text": BTN_CANCEL}]],
        "resize_keyboard": True,
    }


def phone_keyboard() -> dict:
    return {
        "keyboard": [
            [{"text": BTN_SHARE_PHONE, "request_contact": True}],
            [{"text": BTN_CANCEL}],
        ],
        "resize_keyboard": True,
    }


def courses_keyboard(course_titles: list[str]) -> dict:
    rows = [[{"text": title}] for title in course_titles[:12]]
    rows.append([{"text": BTN_CANCEL}])
    return {"keyboard": rows, "resize_keyboard": True}


class TelegramBotHandler:
    """Stateful conversation handler for Telegram updates."""

    def __init__(self, token: str | None = None, sender=None):
        cfg_token, _ = get_telegram_config()
        self.token = (token or cfg_token or "").strip()
        self.sessions: dict[int, dict] = {}
        self._seen_updates: set[int] = set()
        self._sender = sender or self._http_send

    def _http_send(self, chat_id: int | str, text: str, reply_markup: dict | None = None) -> bool:
        if not self.token:
            return False
        payload = {
            "chat_id": chat_id,
            "text": text,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        }
        if reply_markup is not None:
            payload["reply_markup"] = reply_markup
        try:
            resp = requests.post(
                f"https://api.telegram.org/bot{self.token}/sendMessage",
                json=payload,
                timeout=10,
            )
            if not resp.ok:
                logger.warning("Bot sendMessage failed (%s): %s", resp.status_code, resp.text[:200])
            return resp.ok
        except Exception as exc:
            logger.warning("Bot sendMessage error: %s", exc)
            return False

    def send(self, chat_id: int | str, text: str, reply_markup: dict | None = None) -> bool:
        return self._sender(chat_id, text, reply_markup)

    def _active_courses(self):
        from landing.models import LandingCourse
        return list(LandingCourse.objects.filter(is_active=True).order_by("order", "id"))

    def _notify_super_admins(self, lead):
        from accounts.models import User
        from accounts.services import log, notify

        admins = list(User.objects.filter(role=User.ROLE_ADMIN, is_active=True))
        if admins:
            notify(
                admins,
                f"Yangi kurs arizasi (Bot): {lead.course}",
                f"{lead.name} · {lead.phone}",
                reverse("panel:landing_leads"),
            )
        log(None, "lead_submit_bot", f"Telegram bot orqali ariza: {lead.name} ({lead.phone}) — {lead.course}")

        _, admin_chat_id = get_telegram_config()
        if admin_chat_id:
            self.send(admin_chat_id, format_lead_message(lead))

    def handle_update(self, update: dict) -> None:
        uid = update.get("update_id")
        if uid is not None:
            if uid in self._seen_updates:
                return
            self._seen_updates.add(uid)
            if len(self._seen_updates) > 2000:
                self._seen_updates.clear()
        msg = update.get("message")
        if not msg:
            return
        chat = msg.get("chat") or {}
        chat_id = chat.get("id")
        if not chat_id:
            return

        text = (msg.get("text") or "").strip()
        contact = msg.get("contact")

        # Global commands
        if text in ("/start", "/menu"):
            self.sessions.pop(chat_id, None)
            from landing.models import LandingPageSetting
            s = LandingPageSetting.get()
            welcome = (
                f"👋 Assalomu alaykum! <b>{html.escape(s.brand_name)} {html.escape(s.brand_city)}</b> rasmiy botiga xush kelibsiz.\n\n"
                "Bu bot orqali kurslarimiz bilan tanishishingiz va 1 daqiqada <b>kursga yozilishingiz</b> mumkin.\n\n"
                "Quyidagi tugmalardan birini tanlang:"
            )
            self.send(chat_id, welcome, main_keyboard())
            return

        if text == "/myid":
            self.send(
                chat_id,
                f"🆔 Sizning Telegram Chat ID raqamingiz: <code>{chat_id}</code>\n\n"
                "Super Admin bildirishnomalarini yoqish uchun ushbu raqamni saytdagi <b>Sozlamalar</b> bo'limiga kiriting.",
                main_keyboard(),
            )
            return

        if text == "/stats":
            _, admin_chat_id = get_telegram_config()
            if str(chat_id) != str(admin_chat_id):
                self.send(chat_id, "⛔ Bu buyruq faqat Super Admin uchun.", main_keyboard())
                return
            from accounts.models import User
            from courses.models import Course
            from landing.models import LandingLead
            n_students = User.objects.filter(role=User.ROLE_STUDENT, is_active=True).count()
            n_courses = Course.objects.filter(is_archived=False).count()
            n_new_leads = LandingLead.objects.filter(status="new").count()
            n_total_leads = LandingLead.objects.count()
            recent = list(LandingLead.objects.order_by("-created_at")[:5])
            lines = [
                "📊 <b>Logistics LMS — Jonli statistika</b>",
                f"👥 Faol studentlar: <b>{n_students}</b>",
                f"📚 Faol kurslar: <b>{n_courses}</b>",
                f"📩 Yangi arizalar: <b>{n_new_leads}</b> (jami: {n_total_leads})",
            ]
            if recent:
                lines.append("\n<b>So'nggi arizalar:</b>")
                for ld in recent:
                    lines.append(f"• {html.escape(ld.name)} — <code>{html.escape(ld.phone)}</code> ({html.escape(ld.course)})")
            self.send(chat_id, "\n".join(lines), main_keyboard())
            return

        if text == BTN_CANCEL:
            self.sessions.pop(chat_id, None)
            self.send(chat_id, "Amal bekor qilindi. Asosiy menyudasiz.", main_keyboard())
            return

        if text == BTN_COURSES:
            self.sessions.pop(chat_id, None)
            courses = self._active_courses()
            if not courses:
                self.send(chat_id, "Hozircha faol kurslar ro'yxati bo'sh.", main_keyboard())
                return
            lines = ["📚 <b>Bizning kurslarimiz:</b>\n"]
            for idx, c in enumerate(courses, 1):
                lines.append(
                    f"<b>{idx}. {html.escape(c.title)}</b>\n"
                    f"   ⏱ {html.escape(c.duration)} · 🎓 {html.escape(c.format)} · 💰 {html.escape(c.price)}"
                )
            lines.append("\nKursga yozilish uchun <b>«📝 Kursga yozilish»</b> tugmasini bosing.")
            self.send(chat_id, "\n".join(lines), main_keyboard())
            return

        if text == BTN_CONTACT:
            self.sessions.pop(chat_id, None)
            from landing.models import LandingPageSetting
            s = LandingPageSetting.get()
            info = (
                f"🏢 <b>{html.escape(s.brand_name)} {html.escape(s.brand_city)}</b>\n\n"
                f"📞 <b>Telefon:</b> <code>{html.escape(s.phone)}</code>\n"
                f"📍 <b>Manzil:</b> {html.escape(s.address)}\n"
            )
            if s.telegram_url:
                info += f"✈️ <b>Telegram:</b> {html.escape(s.telegram_url)}\n"
            if s.instagram_url:
                info += f"📸 <b>Instagram:</b> {html.escape(s.instagram_url)}\n"
            self.send(chat_id, info, main_keyboard())
            return

        if text == BTN_ENROLL:
            courses = self._active_courses()
            titles = [c.title for c in courses] or ["Logistika kursi"]
            self.sessions[chat_id] = {"step": "course", "courses": titles}
            self.send(
                chat_id,
                "📝 <b>Kursga yozilish (1/3)</b>\n\nQaysi yo'nalishda o'qimoqchisiz? Quyidan tanlang:",
                courses_keyboard(titles),
            )
            return

        # Active enrollment wizard
        state = self.sessions.get(chat_id)
        if not state:
            self.send(chat_id, "Quyidagi tugmalardan birini tanlang:", main_keyboard())
            return

        step = state.get("step")
        if step == "course":
            chosen = text
            if not chosen or len(chosen) > 160:
                self.send(chat_id, "Iltimos, kurs nomini tugmalardan tanlang.", courses_keyboard(state["courses"]))
                return
            state["course"] = chosen
            state["step"] = "name"
            self.send(
                chat_id,
                f"✅ Tanlangan kurs: <b>{html.escape(chosen)}</b>\n\n"
                "📝 <b>Kursga yozilish (2/3)</b>\nIsm va familiyangizni yozing (masalan: <i>Sardorbek Aliyev</i>):",
                cancel_keyboard(),
            )
            return

        if step == "name":
            if len(text) < 2 or len(text) > 120:
                self.send(chat_id, "Iltimos, to'g'ri ism va familiyangizni kiriting.", cancel_keyboard())
                return
            state["name"] = text
            state["step"] = "phone"
            self.send(
                chat_id,
                "📝 <b>Kursga yozilish (3/3)</b>\n\n"
                "Telefon raqamingizni yuboring (pastdagi tugmani bosing yoki <code>+998 90 123 45 67</code> ko'rinishida yozing):",
                phone_keyboard(),
            )
            return

        if step == "phone":
            raw_phone = (contact.get("phone_number") if contact else "") or text
            phone = _normalize_phone(raw_phone)
            if not phone:
                self.send(
                    chat_id,
                    "❗️ Telefon raqami noto'g'ri. Iltimos, <code>+998 90 123 45 67</code> ko'rinishida yozing yoki tugmani bosing.",
                    phone_keyboard(),
                )
                return

            from datetime import timedelta
            from django.utils import timezone
            from landing.models import LandingLead

            recent_cutoff = timezone.now() - timedelta(seconds=15)
            lead = LandingLead.objects.filter(
                phone=phone, course=state["course"], created_at__gte=recent_cutoff
            ).first()
            is_new = lead is None
            if is_new:
                lead = LandingLead.objects.create(
                    name=state["name"],
                    phone=phone,
                    course=state["course"],
                    source="telegram_bot",
                )
            self.sessions.pop(chat_id, None)
            if is_new:
                self._notify_super_admins(lead)
            self.send(
                chat_id,
                "🎉 <b>Arizangiz muvaffaqiyatli qabul qilindi!</b>\n\n"
                f"👤 <b>Ism:</b> {html.escape(lead.name)}\n"
                f"📞 <b>Telefon:</b> <code>{html.escape(lead.phone)}</code>\n"
                f"📚 <b>Kurs:</b> {html.escape(lead.course)}\n\n"
                "Tez orada menejerlarimiz siz bilan bog'lanadi.",
                main_keyboard(),
            )
            return
