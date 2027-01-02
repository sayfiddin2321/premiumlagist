"""Interaktiv Telegram bot: kurslar, filiallar, ariza, natijalar va yopiq guruh himoyasi.

- /start bind_<token>   o'quvchi akkauntini Telegram bilan bog'lash
- /start lead_<token>   saytda ariza qoldirgan mijozga kurs haqida to'liq ma'lumot
- /start subj_<slug>, branch_<slug>, form_<slug>   reklama havolalari
- chat_join_request     yakuniy test yopiq guruhiga faqat havola egasini kiritadi
- /stop                 eslatma va ommaviy xabarlarni o'chirish (/start qayta yoqadi)
- /stats                Super Admin uchun jonli statistika
- uch til: UZ / RU / EN (har bir foydalanuvchi uchun alohida saqlanadi)

Bot sayt bilan bitta bazada (PostgreSQL) ishlaydi, qo'shimcha kutubxona talab qilmaydi.
"""
import copy
import html
import logging
from datetime import timedelta

import requests
from django.db.models import Sum
from django.utils import timezone

from core.i18n import SUPPORTED_LANGUAGES, normalize_lang, set_current_language, tr, fold_uz
from core.i18n import translate as _
from core.telegram import get_telegram_config, public_base_url
from crm.services import normalize_phone

logger = logging.getLogger(__name__)

BTN_COURSES = "📚 Kurslar"
BTN_BRANCHES = "🏢 Filiallarimiz"
BTN_ENROLL = "📝 Kursga yozilish"
BTN_CONTACT = "📞 Aloqa"
BTN_RESULTS = "📊 Natijalarim"
BTN_LANG = "🌐 Til / Язык / Language"
BTN_CANCEL = "❌ Bekor qilish"
BTN_SHARE_PHONE = "📞 Telefon raqamni yuborish"
BUTTONS = (BTN_COURSES, BTN_BRANCHES, BTN_ENROLL, BTN_CONTACT, BTN_RESULTS, BTN_LANG, BTN_CANCEL, BTN_SHARE_PHONE)
STATE_TTL = timedelta(days=3)
LANG_BUTTONS = {"🇺🇿 Özbekça": "uz", "🇷🇺 Русский": "ru", "🇬🇧 English": "en"}


def esc(v) -> str:
    return html.escape(tr(v), quote=False)


def canonical_button(text: str) -> str | None:
    """Tugma qaysi tilda bosilgan bo'lmasin, uning asl nomini qaytaradi."""
    text = fold_uz(text)  # Telegramda eski yozuvdagi tugmalar ham saqlanib qolgan bo'lishi mumkin
    for b in BUTTONS:
        if text == fold_uz(b) or any(text == fold_uz(_(b, lang)) for lang in SUPPORTED_LANGUAGES):
            return b
    return None


def _kb(rows) -> dict:
    return {"keyboard": rows, "resize_keyboard": True}


def main_keyboard() -> dict:
    return _kb([[{"text": _(BTN_ENROLL)}, {"text": _(BTN_COURSES)}],
                [{"text": _(BTN_BRANCHES)}, {"text": _(BTN_CONTACT)}],
                [{"text": _(BTN_RESULTS)}, {"text": BTN_LANG}]])


def cancel_keyboard() -> dict:
    return _kb([[{"text": _(BTN_CANCEL)}]])


def phone_keyboard() -> dict:
    return _kb([[{"text": _(BTN_SHARE_PHONE), "request_contact": True}], [{"text": _(BTN_CANCEL)}]])


def choices_keyboard(items: list[str]) -> dict:
    return _kb([[{"text": x}] for x in items[:40]] + [[{"text": _(BTN_CANCEL)}]])


class TelegramBotHandler:
    """Suhbat holati va xavfsizlik tekshiruvlari."""

    def __init__(self, token: str | None = None, sender=None, location_sender=None):
        self.token = (token or get_telegram_config()[0] or "").strip()
        self.sessions: dict[int, dict] = {}
        self._seen_updates: set[int] = set()
        self._sender = sender or self._http_send
        self._location_sender = location_sender or self._http_send_location

    # -------------------------------------------------------------- yuborish
    def _http_send(self, chat_id, text, reply_markup=None) -> bool:
        if not self.token:
            return False
        payload = {"chat_id": chat_id, "text": text[:4096], "parse_mode": "HTML", "disable_web_page_preview": True}
        if reply_markup is not None:
            payload["reply_markup"] = reply_markup
        try:
            resp = requests.post(f"https://api.telegram.org/bot{self.token}/sendMessage", json=payload, timeout=10)
            if not resp.ok:
                logger.warning("Bot sendMessage failed (%s): %s", resp.status_code, resp.text[:200])
            return resp.ok
        except requests.RequestException as exc:
            logger.warning("Bot sendMessage error: %s", str(exc).replace(self.token, "***"))
            return False

    def _http_send_location(self, chat_id, latitude: float, longitude: float, title="", address="") -> bool:
        """Nomi berilsa xaritada yozuvli belgi (venue), berilmasa oddiy nuqta yuboradi."""
        if not self.token:
            return False
        payload = {"chat_id": chat_id, "latitude": float(latitude), "longitude": float(longitude)}
        if title:
            payload.update(title=title[:120], address=(address or title)[:200])
        try:
            resp = requests.post(
                f"https://api.telegram.org/bot{self.token}/{'sendVenue' if title else 'sendLocation'}",
                json=payload,
                timeout=10,
            )
            if not resp.ok:
                logger.warning("Bot sendLocation failed (%s): %s", resp.status_code, resp.text[:200])
            return resp.ok
        except requests.RequestException as exc:
            logger.warning("Bot sendLocation error: %s", str(exc).replace(self.token, "***"))
            return False

    def send(self, chat_id, text, reply_markup=None) -> bool:
        return self._sender(chat_id, text, reply_markup)

    def send_location(self, chat_id, latitude: float, longitude: float) -> bool:
        return self._location_sender(chat_id, latitude, longitude)

    def send_branch_point(self, chat_id, b) -> bool:
        """Filialni xaritada nomi va to'liq manzili bilan yuboradi (koordinatasi kiritilgan bo'lsa)."""
        if b is None or b.latitude is None or b.longitude is None:
            return False
        if self._location_sender == self._http_send_location:
            return self._http_send_location(chat_id, b.latitude, b.longitude, tr(b.name),
                                            ", ".join(x for x in (tr(b.city), tr(b.address)) if x))
        return self.send_location(chat_id, b.latitude, b.longitude)

    # -------------------------------------------------------------- foydalanuvchi
    def _touch_user(self, chat_id, from_user):
        """Foydalanuvchini va uning tilini bazada saqlaydi, joriy tilni o'rnatadi."""
        from accounts.models import User
        from crm.models import BotUser
        name = " ".join(x for x in (from_user.get("first_name"), from_user.get("last_name")) if x)[:150]
        code = (from_user.get("language_code") or "uz").split("-")[0]
        bu, created = BotUser.objects.get_or_create(chat_id=chat_id, defaults={
            "name": name, "username": (from_user.get("username") or "")[:80],
            "language": code if code in SUPPORTED_LANGUAGES else "uz"})
        if created:
            lang = User.objects.filter(telegram_id=chat_id).values_list("language", flat=True).first()
            if lang:
                BotUser.objects.filter(pk=bu.pk).update(language=lang)
                bu.language = lang
        else:
            BotUser.objects.filter(pk=bu.pk).update(last_seen=timezone.now(), name=name or bu.name, is_blocked=False)
        set_current_language(bu.language)
        return bu

    def _load_state(self, bu):
        """Chala arizani bazadan oladi. Uch kundan eski holat tashlanadi: kurs va filiallar o'zgargan bo'lishi mumkin."""
        fresh = bu.state and bu.state_at and timezone.now() - bu.state_at < STATE_TTL
        if fresh:
            self.sessions[bu.chat_id] = copy.deepcopy(bu.state)
        else:
            self.sessions.pop(bu.chat_id, None)

    def _save_state(self, bu):
        from crm.models import BotUser
        state = self.sessions.get(bu.chat_id) or {}
        if state != bu.state:
            BotUser.objects.filter(pk=bu.pk).update(state=state, state_at=timezone.now() if state else None)

    def _mute(self, chat_id, muted):
        from crm.models import BotUser
        return BotUser.objects.filter(chat_id=chat_id).exclude(is_muted=muted).update(is_muted=muted)

    def _set_language(self, chat_id, lang):
        from accounts.models import User
        from crm.models import BotUser
        lang = normalize_lang(lang)
        BotUser.objects.filter(chat_id=chat_id).update(language=lang)
        User.objects.filter(telegram_id=chat_id).update(language=lang)
        set_current_language(lang)
        self.send(chat_id, _("✅ Til o'zgartirildi. Quyidagi tugmalardan birini tanlang:"), main_keyboard())

    # -------------------------------------------------------------- ma'lumotlar
    def _active_courses(self):
        from landing.models import LandingCourse
        return list(LandingCourse.objects.select_related("subject", "branch").filter(is_active=True).order_by("order", "id"))

    def _active_branches(self):
        from crm.models import Branch
        return list(Branch.objects.filter(is_active=True).order_by("-is_headquarters", "name"))

    @staticmethod
    def _course_line(idx, c):
        subj = f" [{esc(c.subject.name)}]" if c.subject_id else ""
        return f"<b>{idx}. {esc(c.title)}</b>{subj}\n   ⏱ {esc(c.duration)} · 🎓 {esc(c.format)} · 💰 {esc(c.price)}"

    @staticmethod
    def _course_card(c):
        lines = [f"📘 <b>{esc(c.title)}</b>", esc(c.description)[:700], "",
                 f"⏱ {_('Davomiyligi')}: {esc(c.duration)}", f"🎓 {_('O‘qish shakli')}: {esc(c.format)}",
                 f"💰 {_('Narxi')}: {esc(c.price)}"]
        if c.modules_list:
            lines.append(f"\n<b>{_('Dastur')}:</b>")
            lines += [f"• {esc(m)}" for m in c.modules_list[:8]]
        return lines

    @staticmethod
    def _branch_lines(b):
        out = []
        if b.city or b.address:
            out.append(f"📍 {esc(b.city)}{', ' + esc(b.address) if b.address else ''}")
        if b.phone:
            out.append(f"📞 <code>{html.escape(b.phone)}</code>")
        if getattr(b, "working_hours", ""):
            out.append(f"🕒 {esc(b.working_hours)}")
        if getattr(b, "map_url", ""):
            out.append(f"🗺 <a href=\"{html.escape(b.map_url)}\">{_('Xaritada ko‘rish')}</a>")
        return out

    # -------------------------------------------------------------- yopiq guruh
    def _handle_join_request_update(self, req: dict) -> None:
        from accounts.models import User
        from quizzes.telegram_invites import handle_join_request, max_uses_for

        chat_id = (req.get("chat") or {}).get("id")
        user_id = (req.get("from") or {}).get("id")
        invite_url = ((req.get("invite_link") or {}).get("invite_link") or "").strip()
        if not (chat_id and user_id and invite_url):
            return
        lang = User.objects.filter(telegram_id=user_id).values_list("language", flat=True).first()
        set_current_language(lang or (req.get("from") or {}).get("language_code") or "uz")
        approved, invite, reason = handle_join_request(chat_id, user_id, invite_url)
        if approved and invite:
            self.send(user_id, "\n".join([
                _("✅ <b>Yopiq guruhga kirish tasdiqlandi!</b>"), "",
                f"🎓 <b>{_('Test')}:</b> {esc(invite.test.title)}",
                f"🔒 <b>{_('Foydalanildi')}:</b> {invite.attempt_number}/{max_uses_for(invite.test, invite.student)}", "",
                _("Havola avtomatik yopildi. O'qishlaringizda omad!")]), main_keyboard())
        elif reason == "unauthorized_user":
            self.send(user_id, _("⛔ <b>Kirish rad etildi.</b>\n\nBu havola boshqa o'quvchiga shaxsan biriktirilgan. "
                                 "Tarqatilgan havola orqali guruhga kirib bo'lmaydi."))
        elif reason == "expired_or_used":
            self.send(user_id, _("⏳ Havolaning muddati tugagan yoki u ishlatib bo'lingan. "
                                 "Limitingiz qolgan bo'lsa, platformadan yangi havola oling."))

    # -------------------------------------------------------------- /start havolalari
    def _start_bind(self, chat_id, from_user, token) -> None:
        from accounts.models import User
        from accounts.services import log
        from quizzes.models import FinalExamInvite

        user = User.objects.filter(telegram_bind_token=token, is_active=True).first() if token else None
        if not user:
            self.send(chat_id, _("❗️ Bog'lash havolasi eskirgan yoki noto'g'ri. Kabinetingizdan qayta urinib ko'ring."),
                      main_keyboard())
            return
        # Bitta o'quvchi havoladan bir necha kishi foydalanmasligi uchun: guruhga kirgandan
        # keyin Telegram akkauntni o'quvchining o'zi almashtira olmaydi.
        if user.telegram_id and user.telegram_id != chat_id and FinalExamInvite.objects.filter(
                student=user, status=FinalExamInvite.APPROVED).exists():
            self.send(chat_id, _("⛔ Bu akkaunt boshqa Telegram profilga bog'langan va yopiq guruhga kirish uchun ishlatilgan. "
                                 "Almashtirish uchun administratorga murojaat qiling."), main_keyboard())
            log(None, "telegram_bind_refused", f"{user.display_name}: tg_id={chat_id}")
            return
        User.objects.filter(telegram_id=chat_id).exclude(pk=user.pk).update(telegram_id=None, telegram_username="")
        user.telegram_id = chat_id
        user.telegram_username = (from_user.get("username") or "")[:80]
        user.save(update_fields=["telegram_id", "telegram_username"])
        log(None, "telegram_bind", f"Telegram bog'landi: {user.display_name} -> tg_id={chat_id}")
        self.send(chat_id, "\n".join([
            _("✅ <b>Telegram akkauntingiz bog'landi!</b>"), "",
            f"👤 <b>{_('O‘quvchi')}:</b> {html.escape(user.display_name)}", "",
            _("Endi saytdagi yakuniy test sahifasida yopiq guruhga shaxsiy havola olishingiz mumkin. "
              "Natijalaringizni shu yerda «📊 Natijalarim» tugmasi orqali ko'rasiz.")]), main_keyboard())

    def _start_lead(self, chat_id, token) -> bool:
        from landing.models import LandingCourse, LandingLead
        lead = LandingLead.objects.select_related("branch", "form", "form__course").filter(
            public_token=token).first() if len(token) >= 10 else None
        if not lead:
            return False
        if not lead.telegram_chat_id:
            LandingLead.objects.filter(pk=lead.pk).update(telegram_chat_id=chat_id)
        course = (lead.form.course if lead.form_id and lead.form.course_id else None) or LandingCourse.objects.filter(
            is_active=True, title__icontains=lead.course[:40]).first()
        lines = [_("👋 Assalomu alaykum, <b>{name}</b>!", name=html.escape(lead.name)),
                 _("Siz <b>{course}</b> yo'nalishiga qiziqish bildirdingiz.", course=esc(lead.course)), ""]
        if course:
            lines += self._course_card(course)
        if lead.form_id and lead.form.bot_text.strip():
            lines += ["", esc(lead.form.bot_text)]
        if lead.branch_id:
            lines += ["", f"🏢 <b>{esc(lead.branch.name)}</b>", *self._branch_lines(lead.branch)]
        lines += ["", _("Menejerimiz tez orada siz bilan bog'lanadi.")]
        self.send(chat_id, "\n".join(lines), main_keyboard())
        self.send_branch_point(chat_id, lead.branch)
        return True

    def _start_subject(self, chat_id, slug) -> bool:
        from crm.models import Subject
        subj = Subject.objects.filter(slug__iexact=slug, is_active=True).first()
        if not subj:
            return False
        courses = [c for c in self._active_courses() if c.subject_id == subj.pk]
        lines = [f"📚 <b>{esc(subj.name)}</b>", esc(subj.description), ""]
        lines += [self._course_line(i, c) for i, c in enumerate(courses, 1)]
        lines += ["", _("Yozilish uchun «📝 Kursga yozilish» tugmasini bosing.")]
        self.send(chat_id, "\n".join(lines), main_keyboard())
        return True

    def _start_branch(self, chat_id, slug) -> bool:
        from crm.models import Branch
        b = Branch.objects.filter(slug__iexact=slug, is_active=True).first()
        if not b:
            return False
        self.send(chat_id, "\n".join([f"🏢 <b>{esc(b.name)}</b>", *self._branch_lines(b), "",
                                      _("Yozilish uchun «📝 Kursga yozilish» tugmasini bosing.")]), main_keyboard())
        self.send_branch_point(chat_id, b)
        return True

    def _start_form(self, chat_id, slug) -> bool:
        """t.me/bot?start=form_<slug> — lid formani sayt o'rniga bot ichida boshlaydi."""
        from crm.models import LeadForm
        f = LeadForm.objects.select_related("course", "branch", "subject").filter(slug=slug, is_active=True).first()
        if not f:
            return False
        lines = [f"<b>{esc(f.headline)}</b>", esc(f.text), *[f"✔️ {esc(x)}" for x in f.benefits_list]]
        if f.price_text:
            lines.append(f"💰 {esc(f.price_text)}")
        self.send(chat_id, "\n".join(x for x in lines if x))
        self._begin_enroll(chat_id, form=f)
        return True

    def _handle_start_payload(self, chat_id, from_user, payload) -> bool:
        kind, _sep, value = payload.partition("_")
        value = value.strip()
        if kind == "bind":
            self._start_bind(chat_id, from_user, value)
            return True
        handler = {"lead": self._start_lead, "subj": self._start_subject, "branch": self._start_branch,
                   "form": self._start_form}.get(kind)
        return bool(handler and value and handler(chat_id, value))

    # -------------------------------------------------------------- bo'limlar
    def _welcome(self, chat_id):
        from accounts.models import PlatformSetting
        from landing.models import LandingPageSetting
        cfg = PlatformSetting.get()
        custom = (cfg.bot_welcome_text or "").strip()
        courses = self._active_courses()
        branches = self._active_branches()
        if custom:
            intro = tr(custom)
        else:
            brand = html.escape(LandingPageSetting.get().brand_name)
            lines = [
                _("👋 Assalomu alaykum! <b>{brand}</b> rasmiy botiga xush kelibsiz.", brand=brand),
                "",
                _("Bu yerda barcha kurslarimiz, filiallarimiz manzili va lokatsiyasi bilan tanishishingiz hamda 1 daqiqada kursga yozilishingiz mumkin."),
            ]
            if courses:
                lines += ["", f"📚 <b>{_('Yo‘nalishlarimiz')}:</b> " + ", ".join(esc(c.title) for c in courses[:6])]
            if branches:
                lines += [f"🏢 <b>{_('Filiallarimiz')}:</b> {len(branches)} ta"]
            lines += ["", _("Quyidagi tugmalardan birini tanlang:")]
            intro = "\n".join(lines)
        self.send(chat_id, intro, main_keyboard())

    def _stats(self, chat_id):
        from accounts.models import User
        if str(chat_id) != str(get_telegram_config()[1]) and not User.objects.filter(
                telegram_id=chat_id, role=User.ROLE_ADMIN, is_active=True).exists():
            self.send(chat_id, _("⛔ Bu buyruq faqat Super Admin (Bosh filial) uchun."), main_keyboard())
            return
        from courses.models import Course
        from crm.models import Branch, Expense, Payment
        from landing.models import LandingLead
        start = timezone.localdate().replace(day=1)
        income = Payment.objects.filter(paid_at__date__gte=start).aggregate(s=Sum("amount"))["s"] or 0
        expense = Expense.objects.filter(expense_date__gte=start).aggregate(s=Sum("amount"))["s"] or 0

        def m(v):
            return f"{v:,}".replace(",", " ")

        lines = [
            _("📊 <b>Bosh filial — Jonli statistika</b>"), "",
            f"🏢 {_('Filiallar')}: <b>{Branch.objects.filter(is_active=True).count()}</b>",
            f"👥 {_('Faol o‘quvchilar')}: <b>{User.objects.filter(role=User.ROLE_STUDENT, is_active=True).count()}</b>",
            f"📚 {_('Kurslar')}: <b>{Course.objects.filter(is_archived=False).count()}</b>",
            f"📩 {_('Yangi lidlar')}: <b>{LandingLead.objects.filter(status='new').count()}</b> / {LandingLead.objects.count()}", "",
            f"<b>{_('Joriy oy')}</b>", f"➕ {_('Kirim')}: <b>{m(income)}</b>", f"➖ {_('Xarajat')}: <b>{m(expense)}</b>",
            f"📈 {_('Sof foyda')}: <b>{m(income - expense)}</b>"]
        recent = LandingLead.objects.select_related("branch").order_by("-created_at")[:5]
        if recent:
            lines += ["", f"<b>{_('So‘nggi lidlar')}</b>"]
            for x in recent:
                br = f" [{esc(x.branch.name)}]" if x.branch_id else ""
                lines.append(f"• {html.escape(x.name)} — <code>{html.escape(x.phone)}</code> ({esc(x.course)}){br}")
        self.send(chat_id, "\n".join(lines), main_keyboard())

    def _results(self, chat_id):
        from accounts.models import User
        from panel import stats as st
        u = User.objects.filter(telegram_id=chat_id, role=User.ROLE_STUDENT, is_active=True).first()
        base = public_base_url()
        if not u:
            self.send(chat_id, _("Natijalarni ko'rish uchun saytdagi kabinetingizga kiring va «Profil» sahifasida "
                                 "Telegram akkauntingizni bog'lang.") + (f"\n\n{base}/login/" if base else ""), main_keyboard())
            return
        d = st.student_detail(u)
        lines = [f"📊 <b>{html.escape(u.display_name)}</b>", "",
                 f"{_('Umumiy o‘zlashtirish')}: <b>{d['percent']:g}%</b> ({d['completed']}/{d['assigned']})"]
        done = [t for t in d["tests"] if t["best"] is not None]
        if done:
            lines += ["", f"<b>{_('Testlar')}</b>"]
            lines += [f"• {esc(t['test'].title)} — <b>{t['best']:g}%</b>" for t in done[:12]]
        if d["tests_todo"]:
            lines += ["", _("Hali ishlanmagan testlar: {n}", n=d["tests_todo"])]
        if base:
            lines += ["", f"{base}/student/"]
        self.send(chat_id, "\n".join(lines), main_keyboard())

    def _branches(self, chat_id):
        branches = self._active_branches()
        if not branches:
            self._contact(chat_id)
            return
        if len(branches) == 1:
            b = branches[0]
            self.send(chat_id, "\n".join([
                f"🏢 <b>{esc(b.name)}</b>" + (f" ⭐ {_('Bosh filial')}" if b.is_headquarters else ""),
                *self._branch_lines(b),
                "",
                _("Yozilish uchun «📝 Kursga yozilish» tugmasini bosing."),
            ]), main_keyboard())
            self.send_branch_point(chat_id, b)
            return
        lines = [_("🏢 <b>Bizning filiallarimiz</b>"), ""]
        for i, b in enumerate(branches, 1):
            lines.append(f"<b>{i}. {esc(b.name)}</b>" + (f" ⭐ {_('Bosh filial')}" if b.is_headquarters else ""))
            lines += [f"   {x}" for x in self._branch_lines(b)]
        lines += ["", _("📍 Lokatsiyani olish uchun pastdan filialni tanlang:")]
        self.sessions[chat_id] = {"step": "pick_branch_loc", "branches": {tr(b.name): b.pk for b in branches}}
        self.send(chat_id, "\n".join(lines), choices_keyboard([tr(b.name) for b in branches]))

    def _courses(self, chat_id):
        courses = self._active_courses()
        if not courses:
            self.send(chat_id, _("Hozircha kurslar ro'yxati bo'sh."), main_keyboard())
            return
        lines = [_("📚 <b>Bizning kurslarimiz</b>"), "", *[self._course_line(i, c) for i, c in enumerate(courses[:30], 1)], "",
                 _("Batafsil ma'lumot olish uchun pastdan kursni tanlang yoki «📝 Kursga yozilish» tugmasini bosing:")]
        self.sessions[chat_id] = {"step": "pick_course_info", "courses": {tr(c.title): c.pk for c in courses[:30]}}
        self.send(chat_id, "\n".join(lines), choices_keyboard([tr(c.title) for c in courses[:30]]))

    def _contact(self, chat_id):
        from accounts.models import PlatformSetting
        from landing.models import LandingPageSetting
        s = LandingPageSetting.get()
        lines = [f"🏢 <b>{html.escape(s.brand_name)} {html.escape(s.brand_city)}</b>", "",
                 f"📞 <b>{_('Telefon')}:</b> <code>{html.escape(s.phone)}</code>", f"📍 <b>{_('Manzil')}:</b> {esc(s.address)}"]
        lines += [f"🔗 {x['label']}: {html.escape(x['url'])}" for x in s.socials]
        extra = (PlatformSetting.get().bot_info_text or "").strip()
        if extra:
            lines += ["", tr(extra)]
        self.send(chat_id, "\n".join(lines), main_keyboard())

    # -------------------------------------------------------------- yozilish ustasi
    def _begin_enroll(self, chat_id, form=None):
        branches, courses = self._active_branches(), self._active_courses()
        if form and form.subject_id:
            courses = [c for c in courses if c.subject_id == form.subject_id] or courses
        state = {"branches": {tr(b.name): b.pk for b in branches}, "courses": {tr(c.title): c.pk for c in courses},
                 "branch_id": form.branch_id if form else None, "course_id": form.course_id if form else None,
                 "form_id": form.pk if form else None}
        if len(branches) == 1:
            state["branch_id"] = branches[0].pk
        self.sessions[chat_id] = state
        self._ask_next(chat_id, state)

    def _ask_next(self, chat_id, state):
        if state["branches"] and not state["branch_id"]:
            state["step"] = "branch"
            self.send(chat_id, _("📝 <b>Kursga yozilish</b>\n\nQaysi filialda o'qimoqchisiz?"), choices_keyboard(list(state["branches"])))
        elif state["courses"] and not state["course_id"]:
            state["step"] = "course"
            self.send(chat_id, _("Qaysi kursda o'qimoqchisiz? Quyidan tanlang:"), choices_keyboard(list(state["courses"])))
        elif not state.get("name"):
            state["step"] = "name"
            self.send(chat_id, _("Ism va familiyangizni yozing (masalan: <i>Sardorbek Aliyev</i>):"), cancel_keyboard())
        else:
            state["step"] = "phone"
            self.send(chat_id, _("Telefon raqamingizni yuboring: pastdagi tugmani bosing yoki "
                                 "<code>+998 90 123 45 67</code> ko'rinishida yozing."), phone_keyboard())

    def _wizard(self, chat_id, state, text, contact):
        step = state.get("step")
        if step == "pick_branch_loc":
            from crm.models import Branch
            pk = next((v for k, v in state["branches"].items() if fold_uz(k).lower() == fold_uz(text).lower()), None)
            if not pk:
                self.send(chat_id, _("Iltimos, pastdagi tugmalardan filialni tanlang."), choices_keyboard(list(state["branches"])))
                return
            b = Branch.objects.filter(pk=pk, is_active=True).first()
            self.sessions.pop(chat_id, None)
            if b:
                self.send(chat_id, "\n".join([
                    f"🏢 <b>{esc(b.name)}</b>" + (f" ⭐ {_('Bosh filial')}" if b.is_headquarters else ""),
                    *self._branch_lines(b),
                ]), main_keyboard())
                self.send_branch_point(chat_id, b)
            return
        if step == "pick_course_info":
            from landing.models import LandingCourse
            pk = next((v for k, v in state["courses"].items() if fold_uz(k).lower() == fold_uz(text).lower()), None)
            if not pk:
                self.send(chat_id, _("Iltimos, pastdagi tugmalardan kursni tanlang."), choices_keyboard(list(state["courses"])))
                return
            c = LandingCourse.objects.filter(pk=pk, is_active=True).first()
            self.sessions.pop(chat_id, None)
            if c:
                self.send(chat_id, "\n".join([*self._course_card(c), "", _("Yozilish uchun «📝 Kursga yozilish» tugmasini bosing.")]), main_keyboard())
            return
        if step in ("branch", "course"):
            options = state["branches"] if step == "branch" else state["courses"]
            pk = next((v for k, v in options.items() if fold_uz(k).lower() == fold_uz(text).lower()), None)
            if not pk:
                self.send(chat_id, _("Iltimos, pastdagi tugmalardan birini tanlang."), choices_keyboard(list(options)))
                return
            state[f"{step}_id"] = pk
        elif step == "name":
            if not 2 <= len(text) <= 120:
                self.send(chat_id, _("Iltimos, ism va familiyangizni to'g'ri kiriting."), cancel_keyboard())
                return
            state["name"] = text
        elif step == "phone":
            phone = normalize_phone((contact or {}).get("phone_number") or text)
            if not phone:
                self.send(chat_id, _("❗️ Raqam noto'g'ri. <code>+998 90 123 45 67</code> ko'rinishida yozing yoki tugmani bosing."),
                          phone_keyboard())
                return
            self._finish_enroll(chat_id, state, phone)
            return
        self._ask_next(chat_id, state)

    def _finish_enroll(self, chat_id, state, phone):
        from accounts.models import PlatformSetting
        from core.i18n import get_current_language
        from crm.models import Branch, LeadForm
        from crm.services import create_lead
        from landing.models import LandingCourse
        course = LandingCourse.objects.select_related("subject").filter(pk=state.get("course_id")).first()
        lead, _created = create_lead(
            name=state["name"], phone=phone, course=course.title if course else "", subject=course.subject if course else None,
            branch=Branch.objects.filter(pk=state.get("branch_id")).first(), source="telegram_bot",
            form=LeadForm.objects.filter(pk=state.get("form_id")).first(), telegram_chat_id=chat_id,
            utm={"source": "telegram"}, language=get_current_language(), telegram_sender=self.send)
        self.sessions.pop(chat_id, None)
        extra = (PlatformSetting.get().bot_after_enroll_text or "").strip()
        self.send(chat_id, "\n".join([
            _("🎉 <b>Arizangiz qabul qilindi!</b>"), "", f"👤 {html.escape(lead.name)}", f"📞 <code>{html.escape(lead.phone)}</code>",
            f"📚 {esc(lead.course)}", "", tr(extra) if extra else _("Menejerimiz tez orada siz bilan bog'lanadi.")]), main_keyboard())
        self.send_branch_point(chat_id, lead.branch)

    # -------------------------------------------------------------- kirish nuqtasi
    def handle_update(self, update: dict) -> None:
        uid = update.get("update_id")
        if uid is not None:
            if uid in self._seen_updates:
                return
            if len(self._seen_updates) > 2000:
                self._seen_updates.clear()
            self._seen_updates.add(uid)
        if "chat_join_request" in update:
            self._handle_join_request_update(update["chat_join_request"])
            return
        msg = update.get("message") or {}
        chat = msg.get("chat") or {}
        chat_id = chat.get("id")
        if not chat_id or chat.get("type", "private") != "private":
            return  # guruhlardagi suhbatga aralashmaydi
        text = (msg.get("text") or "").strip()
        from_user = msg.get("from") or {}
        bu = self._touch_user(chat_id, from_user)
        self._load_state(bu)
        try:
            self._handle_message(chat_id, from_user, text, msg)
        finally:
            self._save_state(bu)

    def _handle_message(self, chat_id, from_user, text, msg) -> None:
        if text == "/stop":
            self._mute(chat_id, True)
            self.send(chat_id, _("🔕 Eslatma va e'lonlar o'chirildi. Qayta yoqish uchun /start bosing."), main_keyboard())
            return
        if text.startswith("/start") or text == "/menu":
            self._mute(chat_id, False)
            self.sessions.pop(chat_id, None)
            parts = text.split(maxsplit=1)
            if len(parts) == 2 and self._handle_start_payload(chat_id, from_user, parts[1].strip()):
                return
            self._welcome(chat_id)
            return
        if text == "/myid":
            self.send(chat_id, _("🆔 Sizning Telegram Chat ID raqamingiz: <code>{chat_id}</code>\n\nBildirishnomalarni yoqish uchun uni "
                                 "paneldagi «Telegram bot» yoki «Filiallar» bo'limiga kiriting.", chat_id=chat_id), main_keyboard())
            return
        if text == "/stats":
            self._stats(chat_id)
            return
        if text in LANG_BUTTONS or fold_uz(text).endswith("O'zbekcha"):
            self._set_language(chat_id, LANG_BUTTONS.get(text, "uz"))
            return
        button = canonical_button(text) if text else None
        if text == "/til" or button == BTN_LANG:
            self.send(chat_id, "Tilni tanlang / Выберите язык / Choose a language", _kb([[{"text": x}] for x in LANG_BUTTONS]))
            return
        if button and button != BTN_SHARE_PHONE:
            self.sessions.pop(chat_id, None)
            if button == BTN_CANCEL:
                self.send(chat_id, _("Amal bekor qilindi."), main_keyboard())
            else:
                {BTN_BRANCHES: self._branches, BTN_COURSES: self._courses, BTN_CONTACT: self._contact,
                 BTN_RESULTS: self._results, BTN_ENROLL: self._begin_enroll}[button](chat_id)
            return
        state = self.sessions.get(chat_id)
        if state:
            self._wizard(chat_id, state, text, msg.get("contact"))
        else:
            self.send(chat_id, _("Quyidagi tugmalardan birini tanlang:"), main_keyboard())
