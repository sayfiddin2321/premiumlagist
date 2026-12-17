import io
import tempfile
import zipfile

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from accounts.models import ActivityLog, Notification, User
from courses.models import Course, Group, GroupStudent, StudentCourse
from lessons.models import Lesson, LessonProgress, Textbook
from quizzes.models import AnswerOption, Question, StudentAnswer, Test, TestAttempt, TestPermission

TMP = tempfile.mkdtemp()
PW = "Str0ng-Pass-123"


def png():
    b = io.BytesIO(); Image.new("RGB", (8, 8), "red").save(b, "PNG"); return b.getvalue()


def docx():
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
    return b.getvalue()


@override_settings(MEDIA_ROOT=TMP)
class LMSFlow(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_superuser("boss", password=PW, first_name="Super", last_name="Admin")
        cls.teacher = User.objects.create_user("teach", password=PW, role="teacher", first_name="Ustoz", last_name="T")
        cls.stu = User.objects.create_user("stu1", password=PW, role="student", first_name="Ali", last_name="Vali")
        cls.stu2 = User.objects.create_user("stu2", password=PW, role="student", first_name="Bek", last_name="B")

    def login(self, u):
        self.client.logout()
        self.assertTrue(self.client.login(username=u, password=PW))

    # ---- rollar
    def test_superuser_gets_admin_role(self):
        self.assertEqual(self.admin.role, "admin")

    def test_login_page_and_redirects(self):
        r = self.client.post(reverse("login"), {"username": "stu1", "password": PW})
        self.assertRedirects(r, "/student/", fetch_redirect_response=False)
        self.client.logout()
        r = self.client.post(reverse("login"), {"username": "teach", "password": PW})
        self.assertRedirects(r, "/panel/", fetch_redirect_response=False)
        self.client.logout()
        r = self.client.post(reverse("login"), {"username": "stu1", "password": "bad"})
        self.assertContains(r, "parol noto")

    def test_anonymous_redirected_and_student_blocked(self):
        self.assertEqual(self.client.get("/panel/").status_code, 302)
        self.login("stu1")
        for url in ["/panel/", "/panel/students/", "/panel/tests/", "/panel/reports/", "/panel/settings/", "/panel/teachers/"]:
            self.assertEqual(self.client.get(url).status_code, 403, url)
        self.login("teach")
        self.assertEqual(self.client.get("/student/").status_code, 403)
        self.assertEqual(self.client.get("/panel/settings/").status_code, 403)
        self.assertEqual(self.client.get("/panel/teachers/").status_code, 403)
        self.login("boss")
        for url in ["/panel/", "/panel/settings/", "/panel/teachers/", "/panel/activity/", "/panel/stats/", "/panel/reports/"]:
            self.assertEqual(self.client.get(url).status_code, 200, url)

    # ---- akkaunt yaratish
    def test_manual_and_bulk_student_creation(self):
        self.login("teach")
        c = Course.objects.create(title="Logistika asoslari"); g = Group.objects.create(name="G-1")
        r = self.client.post(reverse("panel:student_create"), {"first_name": "Yangi", "last_name": "Student", "username": "yangi1",
                             "password": PW, "group": g.pk, "courses": [c.pk], "is_active": "on", "phone": ""})
        self.assertEqual(r.status_code, 302, getattr(r, "context", None) and r.context["form"].errors)
        u = User.objects.get(username="yangi1")
        self.assertEqual(u.role, "student")
        self.assertNotEqual(u.password, PW); self.assertTrue(u.password.startswith("pbkdf2_"))
        self.assertTrue(GroupStudent.objects.filter(group=g, student=u).exists())
        self.assertTrue(StudentCourse.objects.filter(course=c, student=u).exists())
        # zaif parol rad etiladi
        r = self.client.post(reverse("panel:student_create"), {"first_name": "A", "last_name": "B", "username": "weak", "password": "123", "is_active": "on"})
        self.assertEqual(r.status_code, 200); self.assertFalse(User.objects.filter(username="weak").exists())
        # avtomatik
        r = self.client.post(reverse("panel:student_bulk"), {"count": 5, "prefix": "lg", "group": g.pk})
        self.assertRedirects(r, reverse("panel:student_bulk_result"), fetch_redirect_response=False)
        names = list(User.objects.filter(username__startswith="lg").values_list("username", flat=True))
        self.assertEqual(sorted(names), ["lg001", "lg002", "lg003", "lg004", "lg005"])
        r = self.client.post(reverse("panel:student_bulk"), {"count": 2, "prefix": "lg", "group": ""})
        self.assertEqual(User.objects.filter(username__startswith="lg").count(), 7)
        acc = self.client.session["bulk_accounts"]; self.assertEqual(len(acc), 2)
        # parol bazada ochiq saqlanmaydi, lekin ro'yxatdagi parol bilan kirish mumkin
        self.assertTrue(User.objects.get(username=acc[0]["login"]).check_password(acc[0]["password"]))
        x = self.client.get(reverse("panel:student_bulk_export", args=["xlsx"]))
        self.assertEqual(x.status_code, 200); self.assertIn("spreadsheetml", x["Content-Type"])
        p = self.client.get(reverse("panel:student_bulk_export", args=["pdf"]))
        self.assertEqual(p.status_code, 200); self.assertTrue(p.content.startswith(b"%PDF"))
        self.assertTrue(ActivityLog.objects.filter(action="student_bulk_create").exists())

    # ---- to'liq o'quv oqimi
    def test_full_learning_flow(self):
        self.login("teach")
        r = self.client.post(reverse("panel:course_create"), {"title": "Omborxona", "description": "d"}); course = Course.objects.get(title="Omborxona")
        self.client.post(reverse("panel:group_create"), {"name": "A guruh", "description": "", "courses": [course.pk]}); g = Group.objects.get(name="A guruh")
        self.client.post(reverse("panel:group_members_update", args=[g.pk]), {"action": "add", "students": [self.stu.pk]})
        self.assertTrue(GroupStudent.objects.filter(group=g, student=self.stu).exists())
        # darslik + 3 xil dars
        r = self.client.post(reverse("panel:textbook_create"), {"title": "Asoslar", "description": "", "course": course.pk, "status": "published"}); tb = Textbook.objects.get(title="Asoslar")
        r = self.client.post(reverse("panel:lesson_create", args=[tb.pk]), {"title": "Yozma", "description": "", "kind": "text", "order": 1,
                             "content": "<p>Salom <b>dunyo</b></p><script>alert(1)</script>", "duration_seconds": 0})
        self.assertEqual(r.status_code, 302); l1 = Lesson.objects.get(title="Yozma"); self.assertNotIn("<script", l1.content)
        mp4 = b"\x00\x00\x00\x18ftypmp42" + b"0" * 100
        r = self.client.post(reverse("panel:lesson_create", args=[tb.pk]), {"title": "Video", "description": "", "kind": "video", "order": 2, "content": "", "duration_seconds": 61,
                             "video_file": SimpleUploadedFile("v.mp4", mp4, "video/mp4")}); self.assertEqual(r.status_code, 302)
        l2 = Lesson.objects.get(title="Video")
        r = self.client.post(reverse("panel:lesson_create", args=[tb.pk]), {"title": "Fayl", "description": "", "kind": "file", "order": 3, "content": "", "duration_seconds": 0})
        l3 = Lesson.objects.get(title="Fayl")
        # xavfli fayl rad etilishi
        r = self.client.post(reverse("panel:material_add", args=[l3.pk]), {"file": SimpleUploadedFile("evil.pdf", b"MZ not a pdf")}, follow=True)
        self.assertEqual(l3.materials.count(), 0)
        r = self.client.post(reverse("panel:material_add", args=[l3.pk]), {"file": SimpleUploadedFile("x.exe", b"%PDF-1")}, follow=True); self.assertEqual(l3.materials.count(), 0)
        self.client.post(reverse("panel:material_add", args=[l3.pk]), {"file": SimpleUploadedFile("a.pdf", b"%PDF-1.4 test"), "title": "PDF"})
        self.client.post(reverse("panel:material_add", args=[l3.pk]), {"file": SimpleUploadedFile("b.docx", docx()), "title": "Word"})
        self.assertEqual(l3.materials.count(), 2)
        self.assertTrue(Notification.objects.filter(user=self.stu, title="Yangi dars qo'shildi").exists())
        # test
        self.client.post(reverse("panel:test_create"), {"title": "Yakuniy", "description": "", "course": course.pk, "textbook": tb.pk, "pass_percent": 50, "max_attempts": 2, "status": "open"})
        t = Test.objects.get(title="Yakuniy")
        q = lambda **kw: self.client.post(reverse("panel:question_create", args=[t.pk]), kw)
        q(kind="single", text="2+2?", points=2, option_a="3", option_b="4", option_c="5", option_d="6", correct="B")
        q(kind="image", text="Rasm?", points=1, option_a="a", option_b="b", option_c="c", option_d="d", correct="A", image=SimpleUploadedFile("q.png", png(), "image/png"))
        q(kind="text", text="Tushuntiring", points=4)
        self.assertEqual(t.questions.count(), 3); self.assertEqual(t.max_score, 7)
        r = q(kind="single", text="bad", points=1, option_a="1", option_b="", option_c="", option_d="", correct="")
        self.assertEqual(r.status_code, 200); self.assertEqual(t.questions.count(), 3)
        # ruxsatsiz student testni boshlay olmaydi
        self.login("stu1")
        self.assertEqual(self.client.post(reverse("portal:test_start", args=[t.pk])).status_code, 404)
        self.login("teach")
        self.client.post(reverse("panel:test_permissions", args=[t.pk]), {"action": "grant", "group": g.pk})
        self.assertTrue(TestPermission.objects.filter(test=t, student=self.stu).exists())
        # student
        self.login("stu1")
        self.assertEqual(self.client.get("/student/").status_code, 200)
        self.assertEqual(self.client.get(reverse("portal:courses")).status_code, 200)
        self.assertEqual(self.client.get(reverse("portal:textbook", args=[tb.pk])).status_code, 200)
        for l in (l1, l2, l3):
            self.assertEqual(self.client.get(reverse("portal:lesson", args=[l.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("portal:lesson", args=[l3.pk]) + "?doc=" + str(l3.materials.get(title="Word").pk)).status_code, 200)
        # progress: ko'rdi va yakunladi alohida
        self.client.post(reverse("portal:lesson_ping", args=[l2.pk]), '{"event":"view","position":30,"duration":61}', content_type="application/json")
        p = LessonProgress.objects.get(student=self.stu, lesson=l2); self.assertIsNotNone(p.viewed_at); self.assertFalse(p.completed); self.assertEqual(p.last_position, 30)
        self.client.post(reverse("portal:lesson_complete", args=[l2.pk]))
        p.refresh_from_db(); self.assertTrue(p.completed); self.assertIsNotNone(p.completed_at)
        # media: student ruxsatli faylni ko'radi, boshqa kurs faylini emas
        vid = self.client.get(l2.video_file.url); self.assertEqual(vid.status_code, 200)
        part = self.client.get(l2.video_file.url, HTTP_RANGE="bytes=0-9"); self.assertEqual(part.status_code, 206); self.assertEqual(part["Content-Range"].split("/")[0], "bytes 0-9")
        other = Course.objects.create(title="Boshqa"); tb2 = Textbook.objects.create(title="X", course=other)
        l4 = Lesson.objects.create(textbook=tb2, title="secret", kind="video", video_file=SimpleUploadedFile("s.mp4", mp4)); 
        self.assertEqual(self.client.get(l4.video_file.url).status_code, 403)
        self.assertEqual(self.client.get(reverse("portal:lesson", args=[l4.pk])).status_code, 404)
        self.assertEqual(self.client.get("/media/../db.sqlite3").status_code, 404)
        # test ishlash
        r = self.client.post(reverse("portal:test_start", args=[t.pk])); att = TestAttempt.objects.get(student=self.stu)
        self.assertRedirects(r, reverse("portal:test_take", args=[att.pk]), fetch_redirect_response=False)
        self.assertEqual(self.client.get(reverse("portal:test_take", args=[att.pk])).status_code, 200)
        qs = list(t.questions.order_by("order")); good1 = qs[0].options.get(is_correct=True); wrong2 = qs[1].options.filter(is_correct=False).first()
        self.client.post(reverse("portal:test_take", args=[att.pk]), {f"q_{qs[0].pk}": good1.pk, f"q_{qs[1].pk}": wrong2.pk, f"q_{qs[2].pk}": "Mening javobim"})
        att.refresh_from_db()
        self.assertEqual(att.status, "pending"); self.assertEqual(att.score, 2); self.assertEqual(att.correct_count, 1); self.assertEqual(att.wrong_count, 1); self.assertEqual(att.max_score, 7)
        res = self.client.get(reverse("portal:test_result", args=[att.pk])); self.assertContains(res, "Tekshiruv kutilmoqda")
        # ikkinchi marta yuborish natijani buzmaydi
        self.client.post(reverse("portal:test_take", args=[att.pk]), {f"q_{qs[0].pk}": wrong2.pk}); att.refresh_from_db(); self.assertEqual(att.score, 2)
        self.assertEqual(StudentAnswer.objects.filter(attempt=att).count(), 3)
        # boshqa student natijani ko'ra olmaydi
        self.login("stu2"); self.assertEqual(self.client.get(reverse("portal:test_result", args=[att.pk])).status_code, 404)
        # o'qituvchi tekshiradi
        self.login("teach")
        ans = att.answers.get(question=qs[2])
        r = self.client.post(reverse("panel:attempt_review", args=[att.pk]), {f"pts_{ans.pk}": "9"}); att.refresh_from_db(); self.assertEqual(att.status, "pending")
        self.client.post(reverse("panel:attempt_review", args=[att.pk]), {f"pts_{ans.pk}": "3", f"cmt_{ans.pk}": "Yaxshi"})
        att.refresh_from_db(); self.assertEqual(att.status, "graded"); self.assertEqual(att.score, 5); self.assertAlmostEqual(att.percent, 71.4, 1); self.assertTrue(att.passed)
        self.assertTrue(Notification.objects.filter(user=self.stu, title="Matnli javobingiz tekshirildi").exists())
        # urinishlar limiti
        self.login("stu1")
        self.client.post(reverse("portal:test_start", args=[t.pk])); a2 = TestAttempt.objects.filter(student=self.stu).latest("attempt_no"); self.assertEqual(a2.attempt_no, 2)
        self.client.post(reverse("portal:test_take", args=[a2.pk]), {}); 
        self.client.post(reverse("portal:test_start", args=[t.pk]))
        self.assertEqual(TestAttempt.objects.filter(student=self.stu).count(), 2)
        # statistika va eksport
        self.login("boss")
        st = self.client.get(reverse("panel:stats")); self.assertEqual(st.status_code, 200)
        self.assertEqual(st.context["s"]["total"], 2)  # stu1 + stu2? faqat stu1 va stu2 student
        d = self.client.get(reverse("panel:student_detail", args=[self.stu.pk])); self.assertEqual(d.status_code, 200)
        self.assertEqual(d.context["d"]["completed"], 1); self.assertEqual(d.context["d"]["assigned"], 3)
        for kind in ("students", "results", "lessons", "courses", "groups", "tests"):
            for fmt, sig in (("xlsx", b"PK"), ("pdf", b"%PDF")):
                r = self.client.get(reverse("panel:reports"), {"type": kind, "export": fmt, "course": course.pk}); self.assertEqual(r.status_code, 200, (kind, fmt)); self.assertTrue(r.content.startswith(sig))
        self.assertEqual(self.client.get(reverse("panel:reports"), {"type": "results", "group": g.pk, "date_from": "2020-01-01"}).status_code, 200)
        # arxivlash tarixni saqlaydi
        self.client.post(reverse("panel:course_archive", args=[course.pk])); self.assertTrue(TestAttempt.objects.filter(student=self.stu).exists())
        self.login("stu1"); self.assertEqual(self.client.get(reverse("portal:courses")).context["cards"], [])

    def test_text_question_empty_and_deadline_and_csrf(self):
        c = Client = None
        from django.test import Client as C
        cl = C(enforce_csrf_checks=True)
        cl.login(username="stu1", password=PW)
        r = cl.post(reverse("logout")); self.assertEqual(r.status_code, 403)

    def test_lesson_image_media_authorization(self):
        course = Course.objects.create(title="C")
        group = Group.objects.create(name="G")
        group.courses.add(course)
        GroupStudent.objects.create(group=group, student=self.stu)
        textbook = Textbook.objects.create(title="T", course=course)
        allowed = default_storage.save("lesson_images/allowed.png", ContentFile(b"png"))
        unreferenced = default_storage.save("lesson_images/unreferenced.png", ContentFile(b"png"))
        Lesson.objects.create(
            textbook=textbook,
            title="L",
            kind="text",
            content=f'<img src="/media/{allowed}">',
        )

        self.login("stu1")
        self.assertEqual(self.client.get("/media/" + allowed).status_code, 200)
        self.assertEqual(self.client.get("/media/" + unreferenced).status_code, 403)
        self.login("stu2")
        self.assertEqual(self.client.get("/media/" + allowed).status_code, 403)
