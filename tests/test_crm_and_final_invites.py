import json
from datetime import date

from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import PlatformSetting, User
from core.bot import TelegramBotHandler
from courses.models import Course, Group, GroupStudent, StudentCourse
from crm.models import Attendance, Branch, Expense, Payment, Subject
from landing.models import LandingLead
from quizzes.models import FinalExamInvite, Test, TestAttempt, TestPermission
from quizzes.telegram_invites import handle_join_request, issue_invite_for_student


class MultiBranchCrmFinanceTests(TestCase):
    def setUp(self):
        self.hq = Branch.objects.create(name="Andijon Bosh Filial", city="Andijon", is_headquarters=True)
        self.b2 = Branch.objects.create(name="Toshkent Chilonzor", city="Toshkent", is_headquarters=False)
        self.subj_math = Subject.objects.create(name="Matematika", icon="math", order=1)
        self.subj_eng = Subject.objects.create(name="Ingliz tili", icon="english", order=2)

        self.super_admin = User.objects.create_user(
            username="superadmin", password="Password123!", role=User.ROLE_ADMIN, first_name="Boshliq"
        )
        self.branch_mgr = User.objects.create_user(
            username="mgr_tash", password="Password123!", role=User.ROLE_BRANCH_ADMIN,
            branch=self.b2, first_name="ToshkentAdmin"
        )
        self.stu1 = User.objects.create_user(
            username="stu1", password="Password123!", role=User.ROLE_STUDENT, branch=self.hq, first_name="Ali"
        )
        self.stu2 = User.objects.create_user(
            username="stu2", password="Password123!", role=User.ROLE_STUDENT, branch=self.b2, first_name="Vali"
        )
        self.course = Course.objects.create(title="Matematika Pro", subject=self.subj_math, branch=self.hq, price=500000)
        self.group = Group.objects.create(name="Mat-1", branch=self.hq, schedule_text="Du-Chor-Ju 14:00")
        GroupStudent.objects.create(group=self.group, student=self.stu1)

    def test_pnl_and_branch_scoping(self):
        today = timezone.localdate()
        Payment.objects.create(branch=self.hq, student=self.stu1, amount=1_000_000, status="paid", for_month=today)
        Expense.objects.create(branch=self.hq, category="rent", title="Ijara HQ", amount=300_000, expense_date=today)
        Payment.objects.create(branch=self.b2, student=self.stu2, amount=600_000, status="paid", for_month=today)
        Expense.objects.create(branch=self.b2, category="marketing", title="IG Target", amount=200_000, expense_date=today)

        # Super Admin sees consolidated P&L (1,600,000 - 500,000 = 1,100,000)
        c = Client()
        c.force_login(self.super_admin)
        resp = c.get(reverse("panel:crm_pnl"))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.context["total_income"], 1_600_000)
        self.assertEqual(resp.context["total_expense"], 500_000)
        self.assertEqual(resp.context["net_profit"], 1_100_000)

        # Branch Admin only sees their own branch (600,000 - 200,000 = 400,000)
        c2 = Client()
        c2.force_login(self.branch_mgr)
        resp2 = c2.get(reverse("panel:crm_pnl"))
        self.assertEqual(resp2.status_code, 200)
        self.assertEqual(resp2.context["total_income"], 600_000)
        self.assertEqual(resp2.context["total_expense"], 200_000)
        self.assertEqual(resp2.context["net_profit"], 400_000)

        # Branch Admin cannot access Super Admin's branches management page
        self.assertEqual(c2.get(reverse("panel:crm_branches")).status_code, 403)

    def test_yuboraman_webhook(self):
        cfg = PlatformSetting.get()
        url = reverse("yuboraman_webhook")
        c = Client()

        # Invalid secret -> 403
        r_bad = c.post(
            url,
            data=json.dumps({"name": "Test", "phone": "+998901112233"}),
            content_type="application/json",
            HTTP_X_WEBHOOK_SECRET="wrong",
        )
        self.assertEqual(r_bad.status_code, 403)

        # Valid secret -> 201 + creates lead linked to branch & subject
        payload = {
            "lead_id": "yb_99881",
            "full_name": "Dilshod Karimov",
            "phone_number": "901234567",
            "course": "Matematika Pro",
            "branch": "Toshkent",
            "utm_source": "instagram",
            "utm_campaign": "ig_math_spring",
        }
        r_ok = c.post(
            url,
            data=json.dumps(payload),
            content_type="application/json",
            HTTP_X_WEBHOOK_SECRET=cfg.yuboraman_webhook_secret,
        )
        self.assertEqual(r_ok.status_code, 201)
        data = r_ok.json()
        self.assertTrue(data["ok"])
        self.assertTrue(data["created"])

        lead = LandingLead.objects.get(pk=data["lead_id"])
        self.assertEqual(lead.phone, "+998 90 123 45 67")
        self.assertEqual(lead.branch_id, self.b2.pk)
        self.assertEqual(lead.subject_id, self.subj_math.pk)
        self.assertEqual(lead.source, "yuboraman")
        self.assertEqual(lead.utm_campaign, "ig_math_spring")

        # Duplicate external_id -> idempotent (created=False)
        r_dup = c.post(
            url,
            data=json.dumps(payload),
            content_type="application/json",
            HTTP_X_WEBHOOK_SECRET=cfg.yuboraman_webhook_secret,
        )
        self.assertEqual(r_dup.status_code, 200)
        self.assertFalse(r_dup.json()["created"])

    def test_group_attendance_and_public_registration(self):
        c = Client()
        c.force_login(self.super_admin)
        att_url = reverse("panel:group_attendance", args=[self.group.pk])
        r = c.post(att_url, {"date": date.today().isoformat(), f"status_{self.stu1.pk}": "present", f"note_{self.stu1.pk}": "Faol"})
        self.assertEqual(r.status_code, 302)
        self.assertTrue(Attendance.objects.filter(group=self.group, student=self.stu1, status="present").exists())

        # Public registration
        c_pub = Client()
        reg_resp = c_pub.post(reverse("register"), {
            "first_name": "Madina",
            "last_name": "Rasulova",
            "phone": "+998 90 555 44 33",
            "branch": self.hq.pk,
            "username": "madina_new",
            "password": "StrongPassword123!",
        })
        self.assertEqual(reg_resp.status_code, 302)
        self.assertTrue(User.objects.filter(username="madina_new", role=User.ROLE_STUDENT, branch=self.hq).exists())

        # Redesigned landing page renders cleanly with UTM
        land_resp = c_pub.get("/?utm_source=instagram&utm_campaign=test_camp")
        self.assertEqual(land_resp.status_code, 200)

    def test_smart_search_auto_student_and_bot_location(self):
        # 1. Auto-generated login & password on student_create
        c = Client()
        c.force_login(self.super_admin)
        r = c.post(reverse("panel:student_create"), {
            "first_name": "Jasur",
            "last_name": "Olimov",
            "phone": "+998 90 777 88 99",
            "branch": self.hq.pk,
            "group": self.group.pk,
            "is_active": True,
        })
        self.assertEqual(r.status_code, 302)
        new_stu = User.objects.get(first_name="Jasur", last_name="Olimov")
        self.assertTrue(new_stu.username.startswith("jasur"))
        self.assertEqual(new_stu.branch_id, self.hq.pk)

        # 2. Global Smart Search (Ctrl+K API)
        sr = c.get(reverse("panel:global_search") + "?q=Jasur")
        self.assertEqual(sr.status_code, 200)
        groups = sr.json().get("groups", [])
        self.assertTrue(any(any("Jasur" in it["title"] for it in g["items"]) for g in groups))

        # 3. Telegram Bot sends real sendLocation pin for branch with coordinates
        self.hq.latitude = 40.7821
        self.hq.longitude = 72.3442
        self.hq.save(update_fields=["latitude", "longitude"])
        sent_msgs, sent_locs = [], []
        bot = TelegramBotHandler(
            token="dummy",
            sender=lambda cid, txt, rm=None: sent_msgs.append((cid, txt)) or True,
            location_sender=lambda cid, lat, lon: sent_locs.append((cid, lat, lon)) or True,
        )
        bot.handle_update({
            "update_id": 5001,
            "message": {"chat": {"id": 8881, "type": "private"}, "from": {"id": 8881}, "text": "/start branch_andijon-bosh-filial"},
        })
        # Also test picking branch by slug directly
        bot._start_branch(8881, self.hq.slug)
        self.assertEqual(sent_locs[-1], (8881, 40.7821, 72.3442))
        self.assertContains(land_resp, "data-catalog")


class FinalExamAntiShareInviteTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="adm", password="Password123!", role=User.ROLE_ADMIN)
        self.student = User.objects.create_user(
            username="stu_exam", password="Password123!", role=User.ROLE_STUDENT, first_name="Sardor"
        )
        self.course = Course.objects.create(title="Logistika Final")
        StudentCourse.objects.create(student=self.student, course=self.course)
        self.test = Test.objects.create(
            title="Yakuniy Imtihon",
            course=self.course,
            status="open",
            pass_percent=60,
            is_final_exam=True,
            telegram_group_id="-1001234567890",
            telegram_group_title="Premium Yopiq Klub",
            telegram_max_uses=2,
            telegram_link_ttl_minutes=60,
        )
        TestPermission.objects.create(test=self.test, student=self.student)

    def test_anti_share_two_use_private_group_flow(self):
        # 1. Cannot issue before passing exam
        ok, msg, inv = issue_invite_for_student(self.test, self.student)
        self.assertFalse(ok)
        self.assertIsNone(inv)

        # Pass the final exam
        TestAttempt.objects.create(
            test=self.test, student=self.student, attempt_no=1,
            status=TestAttempt.GRADED, score=9, max_score=10,
            finished_at=timezone.now(), test_snapshot={"pass_percent": 60},
        )

        # 2. Cannot issue before binding Telegram ID
        ok, msg, inv = issue_invite_for_student(self.test, self.student)
        self.assertFalse(ok)

        # 3. Bind Telegram via bot `/start bind_<token>`
        token = self.student.ensure_telegram_bind_token()
        sent = []
        bot = TelegramBotHandler(token="dummy", sender=lambda cid, txt, rm=None: sent.append((cid, txt)) or True)
        bot.handle_update({
            "update_id": 1001,
            "message": {
                "chat": {"id": 777001},
                "from": {"id": 777001, "username": "sardor_tg"},
                "text": f"/start bind_{token}",
            },
        })
        self.student.refresh_from_db()
        self.assertEqual(self.student.telegram_id, 777001)

        # 4. Issue Link #1 (1/2)
        counter = {"n": 0}
        def fake_creator(chat_id, **kwargs):
            counter["n"] += 1
            return True, f"https://t.me/+secret_link_{counter['n']}"

        ok1, _m1, inv1 = issue_invite_for_student(self.test, self.student, api_creator=fake_creator)
        self.assertTrue(ok1)
        self.assertEqual(inv1.attempt_number, 1)

        # 5. Student forwards Link #1 to a STRANGER (tg_id=999999) -> MUST BE DECLINED!
        declined = []
        approved = []
        revoked = []
        res_ok, _i, reason = handle_join_request(
            "-1001234567890", 999999, inv1.invite_link,
            approver=lambda c, u: approved.append((c, u)) or (True, "ok"),
            decliner=lambda c, u: declined.append((c, u)) or (True, "ok"),
            revoker=lambda c, l: revoked.append((c, l)) or (True, "ok"),
        )
        self.assertFalse(res_ok)
        self.assertEqual(reason, "unauthorized_user")
        self.assertEqual(declined, [("-1001234567890", 999999)])
        self.assertEqual(approved, [])
        inv1.refresh_from_db()
        self.assertEqual(inv1.blocked_attempts, 1)
        self.assertEqual(inv1.status, FinalExamInvite.ACTIVE)

        # 6. Now OWNER student (tg_id=777001) uses Link #1 -> APPROVED & IMMEDIATELY REVOKED!
        res_ok2, _i2, reason2 = handle_join_request(
            "-1001234567890", 777001, inv1.invite_link,
            approver=lambda c, u: approved.append((c, u)) or (True, "ok"),
            decliner=lambda c, u: declined.append((c, u)) or (True, "ok"),
            revoker=lambda c, l: revoked.append((c, l)) or (True, "ok"),
        )
        self.assertTrue(res_ok2)
        self.assertEqual(reason2, "approved")
        self.assertEqual(approved, [("-1001234567890", 777001)])
        self.assertEqual(revoked, [("-1001234567890", inv1.invite_link)])
        inv1.refresh_from_db()
        self.assertEqual(inv1.status, FinalExamInvite.APPROVED)

        # 7. Issue Link #2 (2/2) and approve owner
        ok2, _m2, inv2 = issue_invite_for_student(self.test, self.student, api_creator=fake_creator)
        self.assertTrue(ok2)
        self.assertEqual(inv2.attempt_number, 2)
        res_ok3, _i3, _r3 = handle_join_request(
            "-1001234567890", 777001, inv2.invite_link,
            approver=lambda c, u: (True, "ok"),
            decliner=lambda c, u: (True, "ok"),
            revoker=lambda c, l: (True, "ok"),
        )
        self.assertTrue(res_ok3)

        # 8. Attempt Link #3 -> BLOCKED (2/2 limit reached!)
        ok3, msg3, inv3 = issue_invite_for_student(self.test, self.student, api_creator=fake_creator)
        self.assertFalse(ok3)
        self.assertIsNone(inv3)
        self.assertIn("2/2", msg3)

        # 9. Super Admin grants +1 extra invite use -> now Link #3 succeeds!
        c = Client()
        c.force_login(self.admin)
        gr = c.post(reverse("panel:crm_telegram_invite_grant", args=[self.test.pk, self.student.pk]))
        self.assertEqual(gr.status_code, 302)
        ok4, _m4, inv4 = issue_invite_for_student(self.test, self.student, api_creator=fake_creator)
        self.assertTrue(ok4)
        self.assertEqual(inv4.attempt_number, 3)
