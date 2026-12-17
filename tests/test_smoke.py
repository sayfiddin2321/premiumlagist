"""Barcha GET sahifalarni to'ldirilgan ma'lumot bilan ochib, 200 qaytishini tekshiradi."""
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import Notification, User
from courses.models import Course, Group, GroupStudent
from lessons.models import Lesson, LessonMaterial, Textbook
from quizzes.models import AnswerOption, Question, Test, TestAttempt, TestPermission
from quizzes import services as qs

PW = "Str0ng-Pass-123"


@override_settings(MEDIA_ROOT=tempfile.mkdtemp())
class Smoke(TestCase):
    def test_all_pages(self):
        admin = User.objects.create_superuser("boss", password=PW)
        stu = User.objects.create_user("s1", password=PW, role="student", first_name="A", last_name="B")
        c = Course.objects.create(title="C"); g = Group.objects.create(name="G"); g.courses.add(c)
        GroupStudent.objects.create(group=g, student=stu)
        tb = Textbook.objects.create(title="T", course=c)
        mp4 = b"\x00\x00\x00\x18ftypmp42" + b"0" * 50
        ls = [Lesson.objects.create(textbook=tb, title="t", kind="text", content="<p>x</p>"),
              Lesson.objects.create(textbook=tb, title="v", kind="video", order=2, video_file=SimpleUploadedFile("v.mp4", mp4)),
              Lesson.objects.create(textbook=tb, title="f", kind="file", order=3)]
        LessonMaterial.objects.create(lesson=ls[2], title="p", file=SimpleUploadedFile("a.pdf", b"%PDF-1.4"))
        t = Test.objects.create(title="X", course=c, status="open", deadline=None, time_limit_minutes=10)
        q1 = Question.objects.create(test=t, kind="single", text="q", points=1)
        for l in "ABCD": AnswerOption.objects.create(question=q1, label=l, text=l, is_correct=l == "A")
        q2 = Question.objects.create(test=t, kind="text", text="e", points=2, order=2)
        TestPermission.objects.create(test=t, student=stu)
        a = TestAttempt.objects.create(test=t, student=stu, attempt_no=1)
        qs.submit_attempt(a, {f"q_{q1.pk}": q1.options.first().pk, f"q_{q2.pk}": "javob"})
        open_a = None
        Notification.objects.create(user=stu, title="n", link="/student/")
        staff_urls = [reverse(f"panel:{n}") for n in ("dashboard", "students", "student_create", "student_bulk", "courses", "course_create",
                      "groups", "group_create", "textbooks", "textbook_create", "tests", "test_create", "stats", "reports",
                      "teachers", "teacher_create", "settings", "activity")]
        staff_urls += [reverse("notifications")]
        for n, a_ in (("student_detail", [stu.pk]), ("student_edit", [stu.pk]), ("course_detail", [c.pk]), ("course_edit", [c.pk]),
                      ("group_detail", [g.pk]), ("group_edit", [g.pk]), ("textbook_detail", [tb.pk]), ("textbook_edit", [tb.pk]),
                      ("lesson_create", [tb.pk]), ("lesson_detail", [ls[0].pk]), ("lesson_detail", [ls[1].pk]), ("lesson_detail", [ls[2].pk]),
                      ("lesson_edit", [ls[1].pk]), ("test_detail", [t.pk]), ("test_edit", [t.pk]), ("question_create", [t.pk]),
                      ("question_edit", [q1.pk]), ("question_edit", [q2.pk]), ("test_attempts", [t.pk]), ("attempt_review", [a.pk])):
            staff_urls.append(reverse(f"panel:{n}", args=a_))
        self.client.login(username="boss", password=PW)
        for u in staff_urls:
            self.assertEqual(self.client.get(u).status_code, 200, u)
        for q in ("?type=%s" % k for k in ("students", "results", "lessons", "courses", "groups", "tests")):
            self.assertEqual(self.client.get(reverse("panel:reports") + q).status_code, 200, q)
        self.client.login(username="s1", password=PW)
        stu_urls = [reverse(f"portal:{n}") for n in ("dashboard", "courses", "tests", "profile")] + [reverse("notifications"),
                    reverse("portal:course_detail", args=[c.pk]), reverse("portal:textbook", args=[tb.pk]),
                    reverse("portal:test_result", args=[a.pk])] + [reverse("portal:lesson", args=[l.pk]) for l in ls]
        for u in stu_urls:
            self.assertEqual(self.client.get(u).status_code, 200, u)
        # test_take sahifasi (jarayondagi urinish)
        t2 = Test.objects.create(title="Y", course=c, status="open", time_limit_minutes=5)
        q3 = Question.objects.create(test=t2, kind="image", text="r", points=1, image=SimpleUploadedFile("i.png", b"x"))
        for l in "ABCD": AnswerOption.objects.create(question=q3, label=l, text=l, is_correct=l == "B")
        TestPermission.objects.create(test=t2, student=stu)
        self.client.post(reverse("portal:test_start", args=[t2.pk]))
        a2 = TestAttempt.objects.get(test=t2, student=stu)
        r = self.client.get(reverse("portal:test_take", args=[a2.pk])); self.assertEqual(r.status_code, 200); self.assertContains(r, "data-left")
        # parol almashtirish
        r = self.client.post(reverse("portal:profile"), {"old_password": PW, "new_password1": "Another-Pass-987", "new_password2": "Another-Pass-987"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.client.get("/student/").status_code, 200)  # sessiya saqlanib qoldi
        # 404 sahifa
        self.assertEqual(self.client.get("/nope/").status_code, 404)
