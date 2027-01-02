"""Bot xotirasi, filial lokatsiyasi, eslatmalar navbati va ommaviy xabar (Telegramga haqiqiy so'rov yuborilmaydi)."""
from datetime import datetime, time, timedelta
from unittest.mock import Mock, patch

import requests
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import PlatformSetting, User
from core import outbox
from core.bot import TelegramBotHandler
from core.outbox import Result
from core.schedule import parse_schedule
from courses.models import Group, GroupStudent
from crm.models import BotMessage, BotUser, Branch, Broadcast, Payment
from landing.models import LandingLead


class ScheduleTests(SimpleTestCase):
    def test_formats(self):
        days = lambda s: [(d, t.strftime("%H:%M")) for d, t in parse_schedule(s)]
        mwf = [(0, "14:00"), (2, "14:00"), (4, "14:00")]
        for text in ("Du-Chor-Ju 14:00", "Dushanba, Chorshanba, Juma 14:00-16:00", "Пн-Ср-Пт 14.00", "Toq kunlar 14:00",
                     "Mon/Wed/Fri 14:00", "du çor ju 14:00"):
            self.assertEqual(days(text), mwf, text)
        self.assertEqual(days("Juft kunlari 9:30"), [(1, "09:30"), (3, "09:30"), (5, "09:30")])
        self.assertEqual(days("Du 10:00, Sha 15:00"), [(0, "10:00"), (5, "15:00")])
        self.assertEqual(len(days("Har kuni 8:00")), 7)
        for text in ("", "kelishilgan holda", "14:00", "Du 25:00"):
            self.assertEqual(days(text), [], text)


class BotStateTests(TestCase):
    def setUp(self):
        self.b = Branch.objects.create(name="Chilonzor", city="Toshkent", address="Bunyodkor 5", latitude=41.28, longitude=69.2,
                                       is_headquarters=True)
        self.sent, self.uid = [], 0
        PlatformSetting.get()

    def bot(self):
        return TelegramBotHandler(token="x", sender=lambda c, t, k=None: self.sent.append((c, t)) or True,
                                  location_sender=lambda *a: self.sent.append(a) or True)

    def say(self, bot, text="", **msg):
        self.uid += 1
        bot.handle_update({"update_id": self.uid, "message": {"chat": {"id": 77, "type": "private"}, "text": text,
                                                              "from": {"id": 77, "first_name": "Ali"}, **msg}})

    def test_enrollment_survives_restart_and_sends_branch_location(self):
        first = self.bot()
        self.say(first, "/start")
        self.say(first, "📝 Kursga yozilish")
        self.say(first, next(iter(first.sessions[77]["courses"])))
        self.say(first, "Ali Valiyev")
        second = self.bot()  # bot qayta ishga tushdi
        self.say(second, "+998 90 123 45 67")
        lead = LandingLead.objects.get(telegram_chat_id=77)
        self.assertEqual((lead.name, lead.branch_id), ("Ali Valiyev", self.b.pk))
        self.assertIn((77, 41.28, 69.2), self.sent)
        self.assertEqual(BotUser.objects.get(chat_id=77).state, {})

    def test_old_state_is_dropped(self):
        bot = self.bot()
        self.say(bot, "/start")
        self.say(bot, "📝 Kursga yozilish")
        BotUser.objects.update(state_at=timezone.now() - timedelta(days=4))
        self.say(self.bot(), "salom")
        self.assertEqual(BotUser.objects.get(chat_id=77).state, {})

    def test_stop_and_start(self):
        bot = self.bot()
        self.say(bot, "/stop")
        self.assertTrue(BotUser.objects.get(chat_id=77).is_muted)
        self.say(bot, "/start")
        self.assertFalse(BotUser.objects.get(chat_id=77).is_muted)

    def test_branch_point_has_name_and_address(self):
        with patch("core.bot.requests.post") as post:
            TelegramBotHandler(token="x").send_branch_point(5, self.b)
        self.assertTrue(post.call_args.args[0].endswith("/sendVenue"))
        body = post.call_args.kwargs["json"]
        self.assertEqual((body["title"], body["address"]), ("Çilonzor", "Toşkent, Bunyodkor 5"))


class OutboxTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="boss", password="x", role=User.ROLE_ADMIN)
        self.branch = Branch.objects.create(name="Bosh", city="Andijon", is_headquarters=True)
        self.g = Group.objects.create(name="L1", branch=self.branch, monthly_fee=600_000, schedule_text="Har kuni 14:00")
        self.stu = [User.objects.create_user(username=f"s{i}", password="x", role=User.ROLE_STUDENT, branch=self.branch,
                                             first_name=f"S{i}", telegram_id=100 + i) for i in range(3)]
        for u in self.stu:
            GroupStudent.objects.create(group=self.g, student=u)
        self.cfg = PlatformSetting.get()
        self.cfg.payment_reminder_on = self.cfg.lesson_reminder_on = True
        self.tz = timezone.get_current_timezone()
        self.today = timezone.localdate()
        self.cfg.payment_reminder_days = str(self.today.day)
        self.cfg.save()
        self.got = []

    def at(self, h, m=0):
        return datetime.combine(self.today, time(h, m), tzinfo=self.tz)

    def send(self, chat, text):
        self.got.append(chat)
        return Result("sent")

    def deliver(self, send=None):
        return outbox.deliver(send or self.send, sleep=lambda s: None)

    def queue(self, n=1, **kw):
        return [BotMessage.objects.create(chat_id=i, kind="broadcast", text="t", dedupe_key=f"k{i}", **kw) for i in range(n)]

    def test_payment_reminder_only_debtors_once(self):
        Payment.objects.create(student=self.stu[0], group=self.g, amount=600_000, for_month=self.today.replace(day=1))
        BotUser.objects.create(chat_id=101, is_muted=True)
        self.assertEqual(outbox.payment_reminders(self.cfg, self.at(9)), 0)  # hali erta
        self.assertEqual(outbox.payment_reminders(self.cfg, self.at(22)), 0)  # kech
        self.assertEqual(outbox.payment_reminders(self.cfg, self.at(10)), 1)
        self.assertEqual(outbox.payment_reminders(self.cfg, self.at(11)), 0)
        m = BotMessage.objects.get()
        self.assertEqual(m.chat_id, 102)
        self.assertIn("600 000", m.text)
        self.cfg.payment_reminder_on = False
        BotMessage.objects.all().delete()
        self.assertEqual(outbox.payment_reminders(self.cfg, self.at(10)), 0)

    def test_short_month_uses_last_day(self):
        self.cfg.payment_reminder_days = "31"
        feb = datetime(2027, 2, 28, 10, tzinfo=self.tz)
        with patch("crm.services.timezone.localdate", return_value=feb.date()):
            GroupStudent.objects.update(joined_at=datetime(2026, 1, 1, tzinfo=self.tz))
            self.assertEqual(outbox.payment_reminders(self.cfg, feb), 3)

    def test_lesson_reminder_window_language_and_dedupe(self):
        User.objects.filter(pk=self.stu[0].pk).update(language="ru")
        self.assertEqual(outbox.lesson_reminders(self.cfg, self.at(12, 59)), 0)
        self.assertEqual(outbox.lesson_reminders(self.cfg, self.at(13)), 3)
        self.assertEqual(outbox.lesson_reminders(self.cfg, self.at(13, 30)), 0)
        self.assertEqual(outbox.lesson_reminders(self.cfg, self.at(14)), 0)
        self.assertIn("Сегодня у вас урок", BotMessage.objects.get(chat_id=100).text)
        self.assertIn("14:00", BotMessage.objects.get(chat_id=101).text)

    def test_delivery_statuses(self):
        self.queue(3)
        BotUser.objects.create(chat_id=1)
        answers = {0: Result("sent"), 1: Result("blocked", "bot was blocked"), 2: Result("failed", "bad")}
        self.deliver(lambda c, t: answers[c])
        self.assertEqual(list(BotMessage.objects.values_list("status", flat=True)), ["sent", "blocked", "failed"])
        self.assertTrue(BotUser.objects.get(chat_id=1).is_blocked)

    def test_rate_limit_pauses_then_gives_up(self):
        self.queue(2)
        limited = lambda c, t: Result("retry", "Too Many Requests", 7)
        self.assertEqual(self.deliver(limited), (0, 7))
        self.assertEqual(BotMessage.objects.filter(status="queued").count(), 2)
        for _ in range(4):
            self.deliver(limited)
        self.assertEqual(BotMessage.objects.get(chat_id=0).status, "failed")
        self.deliver()
        self.assertEqual(self.got, [1])

    def test_expired_and_interrupted_are_not_sent(self):
        now = timezone.now()
        self.queue(1, expires_at=now - timedelta(minutes=1))
        BotMessage.objects.create(chat_id=9, kind="broadcast", text="t", dedupe_key="z", status="sending",
                                  updated_at=now - timedelta(minutes=10))
        self.deliver()
        self.assertEqual(self.got, [])
        self.assertEqual(set(BotMessage.objects.values_list("status", flat=True)), {"skipped", "failed"})

    def test_http_results(self):
        def post(code, **data):
            return patch("core.outbox.requests.post", return_value=Mock(ok=code == 200, status_code=code, json=lambda: data))
        for code, data, status in ((200, {}, "sent"), (403, {"description": "Forbidden"}, "blocked"), (400, {"description": "x"}, "failed"),
                                   (500, {}, "retry")):
            with post(code, **data):
                self.assertEqual(outbox.telegram_send("T", 1, "a").status, status)
        with post(429, description="x", parameters={"retry_after": 33}):
            self.assertEqual(outbox.telegram_send("T", 1, "a").retry_after, 33)
        with patch("core.outbox.requests.post", side_effect=requests.ReadTimeout("https://api.telegram.org/botSECRET/")):
            r = outbox.telegram_send("SECRET", 1, "a")
        self.assertEqual(r.status, "failed")
        self.assertNotIn("SECRET", r.error)

    def test_broadcast_flow(self):
        self.client.force_login(self.admin)
        url = reverse("panel:broadcasts")
        r = self.client.post(url, {"text": "Ertaga <dars> yo'q", "audience": "students", "group": self.g.pk})
        b = Broadcast.objects.get()
        self.assertRedirects(r, f"{url}?draft={b.pk}")
        self.assertEqual(BotMessage.objects.count(), 0)  # tasdiqlanmaguncha yuborilmaydi
        for _ in range(2):
            self.client.post(url, {"action": "send", "id": b.pk})
        self.assertEqual(BotMessage.objects.filter(broadcast=b).count(), 3)
        text = BotMessage.objects.first().text
        self.assertIn("&lt;dars&gt;", text)
        self.assertIn("/stop", text)
        outbox.deliver(self.send, limit=1, sleep=lambda s: None)
        self.client.post(url, {"action": "cancel", "id": b.pk})
        self.deliver()
        self.assertEqual(len(self.got), 1)
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_broadcast_audiences_and_access(self):
        LandingLead.objects.create(name="L", phone="1", course="x", telegram_chat_id=555)
        LandingLead.objects.create(name="S", phone="1", course="x", telegram_chat_id=100)
        BotUser.objects.create(chat_id=777)
        Payment.objects.create(student=self.stu[0], group=self.g, amount=600_000, for_month=self.today.replace(day=1))
        chats = {a: outbox.broadcast_chats(Broadcast(text="x", audience=a)) for a in ("students", "debtors", "leads", "all")}
        self.assertEqual(chats, {"students": [100, 101, 102], "debtors": [101, 102], "leads": [555], "all": [100, 101, 102, 777]})
        mgr = User.objects.create_user(username="m", password="x", role=User.ROLE_BRANCH_ADMIN, branch=self.branch)
        self.client.force_login(mgr)
        self.assertEqual(self.client.get(reverse("panel:broadcasts")).status_code, 403)

    def test_settings_validation_and_page(self):
        self.client.force_login(self.admin)
        Group.objects.create(name="Tushunarsiz", schedule_text="kelishamiz")
        url = reverse("panel:bot_settings")
        self.assertContains(self.client.get(url), "Tushunarsiz")
        data = {"payment_reminder_on": "on", "payment_reminder_days": "40", "reminder_hour": "3", "lesson_reminder_minutes": "5"}
        self.assertEqual(set(self.client.post(url, data).context["form"].errors),
                         {"payment_reminder_days", "reminder_hour", "lesson_reminder_minutes"})
        self.client.post(url, {**data, "payment_reminder_days": "25; 5,5", "reminder_hour": "9", "lesson_reminder_minutes": "30"})
        self.cfg.refresh_from_db()
        self.assertEqual((self.cfg.payment_reminder_days, self.cfg.reminder_hour, self.cfg.lesson_reminder_on), ("5, 25", 9, False))
