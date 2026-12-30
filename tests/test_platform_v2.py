"""Yangi platforma imkoniyatlari: tillar, filial chegarasi, lid formalari, test vaqti."""
from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from courses.models import Course, StudentCourse
from crm.guide import sections_for
from crm.models import Branch
from landing.models import LandingLead
from quizzes.models import AnswerOption, Question, Test, TestAttempt, TestPermission


class PlatformV2Tests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.hq = Branch.objects.create(name="Bosh filial", is_headquarters=True)
        cls.b1 = Branch.objects.create(name="Birinchi")
        cls.b2 = Branch.objects.create(name="Ikkinchi")
        mk = User.objects.create_user
        cls.admin = mk("sinov_admin", password="x", role="admin")
        cls.manager = mk("sinov_menejer", password="x", role="branch_admin", branch=cls.b1)
        cls.s1 = mk("sinov_oquvchi1", password="x", role="student", branch=cls.b1)
        cls.s2 = mk("sinov_oquvchi2", password="x", role="student", branch=cls.b2)
        cls.course = Course.objects.create(title="Kurs", created_by=cls.admin)
        cls.test = Test.objects.create(course=cls.course, title="Sinov testi", status="open", created_by=cls.admin)
        q = Question.objects.create(test=cls.test, kind="single", text="Savol", points=1, order=1)
        cls.right = AnswerOption.objects.create(question=q, label="A", text="A", is_correct=True)
        AnswerOption.objects.create(question=q, label="B", text="B", is_correct=False)
        cls.q = q

    def _pass_test(self, student):
        StudentCourse.objects.get_or_create(course=self.course, student=student)
        TestPermission.objects.get_or_create(test=self.test, student=student, defaults={"granted_by": self.admin})
        self.client.force_login(student)
        self.client.post(reverse("portal:test_start", args=[self.test.pk]))
        a = TestAttempt.objects.get(test=self.test, student=student)
        self.client.post(reverse("portal:test_take", args=[a.pk]), {f"q_{self.q.pk}": self.right.pk})
        a.refresh_from_db()
        return a

    def test_finish_time_is_stored(self):
        a = self._pass_test(self.s1)
        self.assertEqual(a.status, "graded")
        self.assertIsNotNone(a.finished_at)

    def test_branch_admin_dashboard_hides_other_branches(self):
        other, own = self._pass_test(self.s2), self._pass_test(self.s1)
        self.client.force_login(self.manager)
        html = self.client.get(reverse("panel:dashboard")).content.decode()
        self.assertIn(reverse("panel:attempt_review", args=[own.pk]), html)
        self.assertNotIn(reverse("panel:attempt_review", args=[other.pk]), html)
        self.assertEqual(self.client.get(reverse("panel:attempt_review", args=[other.pk])).status_code, 404)

    def test_invite_redirect_stays_on_site(self):
        self.client.force_login(self.s1)
        r = self.client.post(reverse("portal:final_exam_invite", args=[self.test.pk]), {"next": "//example.com/x"})
        self.assertNotIn("example.com", r["Location"])

    def test_language_switch_changes_pages(self):
        for lang, word in (("ru", "Войти"), ("en", "Sign in"), ("uz", "Kiriş")):
            self.client.post("/i18n/set-language/", {"lang": lang, "next": "/"})
            html = self.client.get("/").content.decode()
            self.assertIn(f'lang="{lang}', html)
            self.assertIn(word, html)

    def test_every_guide_section_is_translated(self):
        from core.i18n import load_catalog
        for lang in ("ru", "en"):
            keys = load_catalog(lang)
            for s in sections_for(self.admin):
                self.assertTrue(keys.get(s["title"]), s["title"])

    def test_public_site_lead_is_saved(self):
        before = LandingLead.objects.count()
        self.client.post(reverse("landing:lead_submit"), {"name": "Sinov Mijoz", "phone": "+998 90 000 00 77",
                                                          "course": ""})
        self.assertEqual(LandingLead.objects.count(), before + 1)
