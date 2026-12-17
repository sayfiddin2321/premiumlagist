import tempfile

from django.db import IntegrityError, transaction
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.forms import SettingsForm
from accounts.models import PlatformSetting, User
from courses.models import Course, Group, GroupStudent, StudentCourse
from lessons.models import Lesson, Textbook
from quizzes.models import AnswerOption, Question, Test, TestAttempt, TestPermission

PW = "Str0ng-Pass-123"


def mk_test(course, n=8, **kw):
    t = Test.objects.create(title="T", course=course, status="open", **kw)
    for i in range(n):
        q = Question.objects.create(test=t, kind="single", text=f"Savol {i}", points=1, order=i + 1)
        for l in "ABCD":
            AnswerOption.objects.create(question=q, label=l, text=f"{l}{i}", is_correct=l == "A")
    return t


class Shuffle(TestCase):
    def test_shuffle_is_stable_per_attempt_and_move_works(self):
        User.objects.create_superuser("boss", password=PW)
        s = User.objects.create_user("s1", password=PW, role="student")
        c = Course.objects.create(title="C"); g = Group.objects.create(name="G"); g.courses.add(c); GroupStudent.objects.create(group=g, student=s)
        t = mk_test(c, shuffle_questions=True, shuffle_options=True); TestPermission.objects.create(test=t, student=s)
        self.client.login(username="s1", password=PW)
        self.client.post(reverse("portal:test_start", args=[t.pk])); a = TestAttempt.objects.get()
        def order():
            r = self.client.get(reverse("portal:test_take", args=[a.pk]))
            return [q.pk for q in r.context["questions"]], [[o.pk for o in q.opts] for q in r.context["questions"]]
        o1, o2 = order(), order()
        self.assertEqual(o1, o2)                                         # qayta yuklaganda o'zgarmaydi
        self.assertNotEqual(o1[0], sorted(o1[0]))                        # haqiqatan aralashgan (seed=attempt.pk)
        # tartiblash
        self.client.login(username="boss", password=PW)
        qs = list(t.questions.order_by("order")); first, second = qs[0], qs[1]
        self.client.post(reverse("panel:question_move", args=[first.pk, "down"]))
        self.assertEqual([q.pk for q in t.questions.order_by("order")][:2], [second.pk, first.pk])
        self.client.post(reverse("panel:question_move", args=[first.pk, "up"]))
        self.assertEqual([q.pk for q in t.questions.order_by("order")][:2], [first.pk, second.pk])
        self.client.post(reverse("panel:question_move", args=[first.pk, "up"]))       # chegarada hech narsa buzilmaydi
        self.assertEqual(t.questions.order_by("order").first().pk, first.pk)
        self.assertEqual(sorted(t.questions.values_list("order", flat=True)), list(range(1, 9)))


class TeacherScope(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser("boss", password=PW)
        self.t1 = User.objects.create_user("t1", password=PW, role="teacher", first_name="T1")
        self.t2 = User.objects.create_user("t2", password=PW, role="teacher", first_name="T2")
        self.c = Course.objects.create(title="C")
        self.g1 = Group.objects.create(name="G1"); self.g2 = Group.objects.create(name="G2")
        for g in (self.g1, self.g2): g.courses.add(self.c)
        self.g1.teachers.add(self.t1); self.g2.teachers.add(self.t2)
        self.s1 = User.objects.create_user("s1", password=PW, role="student", first_name="A"); GroupStudent.objects.create(group=self.g1, student=self.s1)
        self.s2 = User.objects.create_user("s2", password=PW, role="student", first_name="B"); GroupStudent.objects.create(group=self.g2, student=self.s2)
        self.t = mk_test(self.c, n=2)
        for s in (self.s1, self.s2): TestPermission.objects.create(test=self.t, student=s)
        self.a2 = TestAttempt.objects.create(test=self.t, student=self.s2, attempt_no=1, status="graded", max_score=2, finished_at="2026-01-01T00:00:00Z")

    def test_default_is_open_to_all_teachers(self):
        self.client.login(username="t1", password=PW)
        self.assertEqual(self.client.get(reverse("panel:students")).context["total"], 2)
        self.assertEqual(self.client.get(reverse("panel:student_detail", args=[self.s2.pk])).status_code, 200)

    def test_scoped_teacher_sees_only_own(self):
        PlatformSetting.objects.all().delete(); PlatformSetting.objects.create(teachers_own_groups_only=True)
        self.client.login(username="t1", password=PW)
        self.assertEqual(self.client.get(reverse("panel:students")).context["total"], 1)
        self.assertEqual(self.client.get(reverse("panel:student_detail", args=[self.s1.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("panel:student_detail", args=[self.s2.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse("panel:student_toggle", args=[self.s2.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("panel:group_detail", args=[self.g2.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("panel:attempt_review", args=[self.a2.pk])).status_code, 404)
        self.assertEqual([g.pk for g in self.client.get(reverse("panel:groups")).context["page"]], [self.g1.pk])
        # begona guruhga student qo'shib bo'lmaydi / begona studentga ruxsat berib bo'lmaydi
        self.client.post(reverse("panel:group_members_update", args=[self.g1.pk]), {"action": "add", "students": [self.s2.pk]})
        self.assertFalse(GroupStudent.objects.filter(group=self.g1, student=self.s2).exists())
        TestPermission.objects.filter(student=self.s2).delete()
        self.client.post(reverse("panel:test_permissions", args=[self.t.pk]), {"action": "grant", "students": [self.s2.pk], "all": "1"})
        self.assertFalse(TestPermission.objects.filter(student=self.s2).exists())
        self.assertTrue(TestPermission.objects.filter(student=self.s1).exists())
        st = self.client.get(reverse("panel:stats")); self.assertEqual(st.context["s"]["total"], 1)
        r = self.client.get(reverse("panel:reports"), {"type": "groups"}); self.assertEqual([row[0] for row in r.context["page"]], ["G1"])
        # o'zi yaratgan student ko'rinadi, yaratgan guruhi unga tegishli
        self.client.post(reverse("panel:student_create"), {"first_name": "N", "last_name": "M", "username": "newone", "password": PW, "is_active": "on"})
        self.assertEqual(self.client.get(reverse("panel:students")).context["total"], 2)
        self.client.post(reverse("panel:group_create"), {"name": "Mening guruhim"}); g = Group.objects.get(name="Mening guruhim")
        self.assertIn(self.t1, g.teachers.all())
        # admin hammasini ko'radi
        self.client.login(username="boss", password=PW)
        self.assertEqual(self.client.get(reverse("panel:students")).context["total"], 3)

    def test_scoped_teacher_course_visibility(self):
        outside = Course.objects.create(title="Outside")
        StudentCourse.objects.create(student=self.s1, course=outside)
        created_course = Course.objects.create(title="Created")
        PlatformSetting.objects.all().delete()
        PlatformSetting.objects.create(teachers_own_groups_only=True)
        self.client.login(username="t1", password=PW)
        self.client.post(reverse("panel:student_create"), {
            "first_name": "New", "last_name": "Student", "username": "created", "password": PW,
            "is_active": "on", "courses": [created_course.pk],
        })
        r = self.client.get(reverse("panel:stats"))
        course_ids = {c.pk for c in r.context["courses"]}
        self.assertIn(self.c.pk, course_ids)
        self.assertIn(created_course.pk, course_ids)
        self.assertNotIn(outside.pk, course_ids)

    def test_teacher_cannot_assign_teachers_to_group(self):
        self.client.login(username="t1", password=PW)
        self.assertNotIn("teachers", self.client.get(reverse("panel:group_create")).context["form"].fields)
        self.client.login(username="boss", password=PW)
        self.assertIn("teachers", self.client.get(reverse("panel:group_create")).context["form"].fields)


@override_settings(MEDIA_ROOT=tempfile.mkdtemp(), X_ACCEL=True)
class XAccel(TestCase):
    def test_header_and_permissions(self):
        s = User.objects.create_user("s1", password=PW, role="student"); User.objects.create_user("s2", password=PW, role="student")
        c = Course.objects.create(title="C"); g = Group.objects.create(name="G"); g.courses.add(c); GroupStudent.objects.create(group=g, student=s)
        tb = Textbook.objects.create(title="T", course=c)
        l = Lesson.objects.create(textbook=tb, title="v", kind="video", video_file=SimpleUploadedFile("v.mp4", b"\x00\x00\x00\x18ftypmp42" + b"0" * 20))
        self.client.login(username="s1", password=PW)
        r = self.client.get(l.video_file.url)
        self.assertEqual(r.status_code, 200); self.assertEqual(r["X-Accel-Redirect"], "/_protected_media/" + l.video_file.name)
        self.assertEqual(r.content, b"")
        self.client.login(username="s2", password=PW)
        self.assertEqual(self.client.get(l.video_file.url).status_code, 403)   # ruxsat tekshiruvi X-Accel'dan oldin


class AttemptSnapshot(TestCase):
    def test_attempt_keeps_test_and_question_snapshot(self):
        admin = User.objects.create_superuser("boss", password=PW)
        student = User.objects.create_user("s1", password=PW, role="student")
        course = Course.objects.create(title="C")
        StudentCourse.objects.create(student=student, course=course)
        test = Test.objects.create(title="Original", course=course, status="open", pass_percent=50,
                                   max_attempts=1, time_limit_minutes=10)
        question = Question.objects.create(test=test, kind="single", text="Original question", points=2)
        correct = AnswerOption.objects.create(question=question, label="A", text="Original correct",
                                               is_correct=True)
        AnswerOption.objects.create(question=question, label="B", text="Original wrong", is_correct=False)
        TestPermission.objects.create(test=test, student=student)

        self.client.login(username="s1", password=PW)
        self.client.post(reverse("portal:test_start", args=[test.pk]))
        attempt = TestAttempt.objects.get(test=test, student=student)
        self.assertEqual(attempt.test_snapshot["title"], "Original")

        self.client.login(username="boss", password=PW)
        self.client.post(reverse("panel:question_edit", args=[question.pk]), {
            "kind": "single", "text": "Changed question", "points": 9,
            "option_a": "Changed correct", "option_b": "Changed wrong", "option_c": "C",
            "option_d": "D", "correct": "B",
        })
        question.refresh_from_db()
        self.assertTrue(question.is_archived)
        replacement = test.questions.get(is_archived=False)
        self.assertEqual(replacement.text, "Changed question")

        test.title = "Changed test"
        test.pass_percent = 90
        test.time_limit_minutes = 1
        test.save(update_fields=["title", "pass_percent", "time_limit_minutes"])

        self.client.login(username="s1", password=PW)
        take = self.client.get(reverse("portal:test_take", args=[attempt.pk]))
        self.assertEqual(take.context["t"].title, "Original")
        self.assertEqual(take.context["t"].time_limit_minutes, 10)
        self.assertEqual(take.context["questions"][0].text, "Original question")
        self.assertEqual(take.context["questions"][0].points, 2)
        self.assertEqual(take.context["questions"][0].opts[0].text, "Original correct")

        self.client.post(reverse("portal:test_take", args=[attempt.pk]), {
            f"q_{question.pk}": correct.pk,
        })
        attempt.refresh_from_db()
        self.assertEqual(attempt.status, "graded")
        self.assertEqual(attempt.score, 2)
        self.assertEqual(attempt.max_score, 2)
        self.assertTrue(attempt.passed)
        result = self.client.get(reverse("portal:test_result", args=[attempt.pk]))
        self.assertContains(result, "Original question")
        self.assertNotContains(result, "Changed question")


class SingletonSettings(TestCase):
    def test_platform_setting_singleton_and_attempt_validation(self):
        PlatformSetting.objects.all().delete()
        first = PlatformSetting.get()
        self.assertEqual(PlatformSetting.get().pk, first.pk)
        with transaction.atomic():
            with self.assertRaises(IntegrityError):
                PlatformSetting.objects.create()

        form = SettingsForm(data={
            "platform_name": "LMS",
            "default_pass_percent": 60,
            "default_max_attempts": 0,
            "teachers_own_groups_only": False,
        }, instance=first)
        self.assertFalse(form.is_valid())
        self.assertIn("default_max_attempts", form.errors)
