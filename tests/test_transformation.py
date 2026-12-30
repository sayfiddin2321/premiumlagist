import os
import tempfile

from django.core.signals import request_finished
from django.db import close_old_connections
from django.conf import settings
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from accounts.models import User
from core.i18n import SUPPORTED_LANGUAGES, load_catalog
from courses.models import Course
from lessons.models import Lesson, Textbook


class MultilingualTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser("qa_admin", password="StrongPassword123!", first_name="Admin")
        self.student = User.objects.create_user("qa_student", password="StrongPassword123!", role="student", first_name="Ali")

    def test_all_locale_catalogs_have_matching_non_empty_keys(self):
        uz = load_catalog("uz")
        ru = load_catalog("ru")
        en = load_catalog("en")
        self.assertTrue(len(uz) > 100)
        self.assertEqual(set(uz.keys()), set(ru.keys()))
        self.assertEqual(set(uz.keys()), set(en.keys()))
        for lang in SUPPORTED_LANGUAGES:
            cat = load_catalog(lang)
            for k, v in cat.items():
                self.assertTrue(v.strip(), f"Empty translation for {lang}:{k}")

    def test_language_switch_persists_across_reload_and_relogin(self):
        c = Client()
        self.assertTrue(c.login(username="qa_student", password="StrongPassword123!"))

        # Default UZ
        r = c.get(reverse("portal:dashboard"))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r["Content-Language"], "uz")
        self.assertContains(r, "Umumiy özlaştiriş")

        # Switch to RU
        r = c.post(reverse("set_language"), {"lang": "ru", "next": reverse("portal:dashboard")})
        self.assertEqual(r.status_code, 302)
        self.student.refresh_from_db()
        self.assertEqual(self.student.language, "ru")

        # Persists on reload
        r = c.get(reverse("portal:dashboard"))
        self.assertEqual(r["Content-Language"], "ru")
        self.assertContains(r, "Общая успеваемость")

        # Switch to EN
        c.post(reverse("set_language"), {"lang": "en", "next": reverse("portal:dashboard")})
        self.student.refresh_from_db()
        self.assertEqual(self.student.language, "en")

        # Logout and re-login in a fresh client (no cookies/session)
        c.post(reverse("logout"))
        c2 = Client()
        self.assertTrue(c2.login(username="qa_student", password="StrongPassword123!"))
        r = c2.get(reverse("portal:dashboard"))
        self.assertEqual(r["Content-Language"], "en")
        self.assertContains(r, "Overall Progress")

    def test_set_language_blocks_open_redirect(self):
        c = Client()
        r = c.post(reverse("set_language"), {"lang": "en", "next": "https://evil.example.com/phish"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r["Location"], "/")

    def test_admin_panel_renders_in_all_languages(self):
        c = Client()
        self.assertTrue(c.login(username="qa_admin", password="StrongPassword123!"))
        expected = {
            "uz": "Boşqaruv paneli",
            "ru": "Панель управления",
            "en": "Dashboard",
        }
        for lang, heading in expected.items():
            c.post(reverse("set_language"), {"lang": lang, "next": reverse("panel:dashboard")})
            r = c.get(reverse("panel:dashboard"))
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r["Content-Language"], lang)
            self.assertContains(r, heading)


class LessonReorderAndSecurityTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser("qa_admin2", password="StrongPassword123!", first_name="Admin")
        self.teacher = User.objects.create_user("qa_teacher", password="StrongPassword123!", role="teacher", first_name="T")
        self.student = User.objects.create_user("qa_student2", password="StrongPassword123!", role="student", first_name="S")
        self.course = Course.objects.create(title="Freight Dispatch")
        self.tb = Textbook.objects.create(title="Module 1", course=self.course, status="published")
        self.l1 = Lesson.objects.create(textbook=self.tb, title="L1", kind="text", order=1)
        self.l2 = Lesson.objects.create(textbook=self.tb, title="L2", kind="text", order=2)

    def test_lesson_move_reorders_lessons(self):
        c = Client()
        self.assertTrue(c.login(username="qa_admin2", password="StrongPassword123!"))
        r = c.post(reverse("panel:lesson_move", args=[self.l2.pk, "up"]))
        self.assertEqual(r.status_code, 302)
        self.l1.refresh_from_db()
        self.l2.refresh_from_db()
        self.assertEqual(self.l2.order, 1)
        self.assertEqual(self.l1.order, 2)

    def test_student_cannot_reorder_lessons_or_download_backup(self):
        c = Client()
        self.assertTrue(c.login(username="qa_student2", password="StrongPassword123!"))
        self.assertEqual(c.post(reverse("panel:lesson_move", args=[self.l2.pk, "up"])).status_code, 403)
        self.assertEqual(c.post(reverse("panel:db_backup")).status_code, 403)

    def test_teacher_cannot_download_db_backup(self):
        c = Client()
        self.assertTrue(c.login(username="qa_teacher", password="StrongPassword123!"))
        self.assertEqual(c.post(reverse("panel:db_backup")).status_code, 403)

    def test_authenticated_student_can_access_public_landing_media(self):
        with tempfile.TemporaryDirectory() as tmp:
            landing_dir = os.path.join(tmp, "landing")
            os.makedirs(landing_dir, exist_ok=True)
            img_path = os.path.join(landing_dir, "hero.png")
            with open(img_path, "wb") as f:
                f.write(b"\x89PNG\r\n\x1a\n")
            with override_settings(MEDIA_ROOT=tmp):
                c = Client()
                self.assertTrue(c.login(username="qa_student2", password="StrongPassword123!"))
                r = c.get("/media/landing/hero.png")
                self.assertEqual(r.status_code, 200)
                # Oqimli javobni yopish request_finished signalini beradi, u esa test bazasi ulanishini uzadi.
                request_finished.disconnect(close_old_connections)
                try:
                    r.close()
                finally:
                    request_finished.connect(close_old_connections)

    def test_course_enrollment_lead_notifies_superadmin_only(self):
        from accounts.models import Notification
        from landing.models import LandingCourse, LandingLead

        course = LandingCourse.objects.filter(is_active=True).first()
        self.assertIsNotNone(course)
        c = Client()
        r = c.post(reverse("landing:lead_submit"), {
            "name": "Azizbek Karimov",
            "phone": "901234567",
            "course": course.title,
        })
        self.assertEqual(r.status_code, 302)
        self.assertIn("lead=ok", r["Location"])

        lead = LandingLead.objects.filter(name="Azizbek Karimov").first()
        self.assertIsNotNone(lead)
        self.assertEqual(lead.phone, "+998 90 123 45 67")

        # Super Admin notified, teacher and student NOT notified
        self.assertTrue(Notification.objects.filter(user=self.admin2 if hasattr(self, "admin2") else self.admin, message__contains="Azizbek Karimov").exists())
        self.assertFalse(Notification.objects.filter(user=self.teacher, message__contains="Azizbek Karimov").exists())
        self.assertFalse(Notification.objects.filter(user=self.student, message__contains="Azizbek Karimov").exists())

        # Visible on Super Admin dashboard and leads page
        admin_c = Client()
        self.assertTrue(admin_c.login(username="qa_admin2", password="StrongPassword123!"))
        dash = admin_c.get(reverse("panel:dashboard"))
        self.assertContains(dash, "Azizbek Karimov")
        self.assertContains(dash, "+998 90 123 45 67")
        leads_page = admin_c.get(reverse("panel:landing_leads"))
        self.assertContains(leads_page, "Azizbek Karimov")

    def test_word_and_pdf_direct_lesson_upload_and_validation(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        from lessons.models import Lesson, LessonMaterial

        with tempfile.TemporaryDirectory() as tmp:
            with override_settings(MEDIA_ROOT=tmp):
                c = Client()
                self.assertTrue(c.login(username="qa_admin2", password="StrongPassword123!"))

                # 1. PDF with UTF-8 BOM uploaded directly during lesson creation
                pdf_file = SimpleUploadedFile("incoterms.pdf", b"\xef\xbb\xbf%PDF-1.7\n1 0 obj\n%%EOF", content_type="application/pdf")
                r = c.post(reverse("panel:lesson_create", args=[self.tb.pk]), {
                    "title": "Incoterms 2020 PDF",
                    "kind": "file",
                    "order": 3,
                    "document_file": pdf_file,
                    "document_title": "Incoterms Qo'llanma",
                })
                self.assertEqual(r.status_code, 302)
                l_pdf = Lesson.objects.get(title="Incoterms 2020 PDF")
                self.assertEqual(l_pdf.materials.count(), 1)
                self.assertEqual(l_pdf.materials.first().title, "Incoterms Qo'llanma")

                # 2. DOCX uploaded directly during lesson creation
                docx_file = SimpleUploadedFile("cmr.docx", b"PK\x03\x04\x14\x00\x00\x00dummy", content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document")
                r = c.post(reverse("panel:lesson_create", args=[self.tb.pk]), {
                    "title": "CMR Word Dars",
                    "kind": "file",
                    "order": 4,
                    "document_file": docx_file,
                })
                self.assertEqual(r.status_code, 302)
                l_docx = Lesson.objects.get(title="CMR Word Dars")
                self.assertEqual(l_docx.materials.count(), 1)
                self.assertEqual(l_docx.materials.first().ext, "docx")

                # 3. RTF-based .doc uploaded via material_add
                doc_rtf = SimpleUploadedFile("contract.doc", b"{\\rtf1\\ansi Shartnoma}", content_type="application/msword")
                r = c.post(reverse("panel:material_add", args=[l_docx.pk]), {"file": doc_rtf})
                self.assertEqual(r.status_code, 302)
                self.assertEqual(l_docx.materials.count(), 2)

                # 4. Fake/malicious PDF rejected
                bad_pdf = SimpleUploadedFile("fake.pdf", b"<script>alert(1)</script>", content_type="application/pdf")
                r = c.post(reverse("panel:lesson_create", args=[self.tb.pk]), {
                    "title": "Bad PDF",
                    "kind": "file",
                    "order": 5,
                    "document_file": bad_pdf,
                })
                self.assertEqual(r.status_code, 200)
                self.assertFalse(Lesson.objects.filter(title="Bad PDF").exists())
                self.assertFalse(LessonMaterial.objects.filter(title="fake.pdf").exists())

    def test_teacher_and_student_profiles_work(self):
        # Teacher profile view + update bio/phone
        tc = Client()
        self.assertTrue(tc.login(username="qa_teacher", password="StrongPassword123!"))
        r = tc.get(reverse("panel:profile"))
        self.assertEqual(r.status_code, 200)
        r = tc.post(reverse("panel:profile"), {
            "form_kind": "info",
            "first_name": "Dilshod",
            "last_name": "Ustoz",
            "phone": "+998 90 555 44 33",
            "bio": "10 yillik xalqaro logistika tajribasi",
        })
        self.assertEqual(r.status_code, 302)
        self.teacher.refresh_from_db()
        self.assertEqual(self.teacher.first_name, "Dilshod")
        self.assertEqual(self.teacher.teacher_profile.bio, "10 yillik xalqaro logistika tajribasi")

        # Student profile view (200) and cannot access staff profile (403)
        sc = Client()
        self.assertTrue(sc.login(username="qa_student2", password="StrongPassword123!"))
        self.assertEqual(sc.get(reverse("portal:profile")).status_code, 200)
        self.assertEqual(sc.get(reverse("panel:profile")).status_code, 403)

    def test_lead_to_student_one_click_conversion_and_credentials(self):
        from courses.models import StudentCourse
        from landing.models import LandingLead

        lead = LandingLead.objects.create(
            name="Jasur Toshmatov",
            phone="+998 91 222 33 44",
            course=self.course.title,
        )
        # Teacher and student blocked
        tc = Client()
        self.assertTrue(tc.login(username="qa_teacher", password="StrongPassword123!"))
        self.assertEqual(tc.post(reverse("panel:landing_lead_convert", args=[lead.pk])).status_code, 403)

        # Super Admin converts in 1 click
        ac = Client()
        self.assertTrue(ac.login(username="qa_admin2", password="StrongPassword123!"))
        r = ac.post(reverse("panel:landing_lead_convert", args=[lead.pk]))
        self.assertEqual(r.status_code, 302)
        lead.refresh_from_db()
        self.assertEqual(lead.status, "enrolled")

        student = User.objects.get(first_name="Jasur", last_name="Toshmatov", role="student")
        self.assertEqual(student.phone, "+998 91 222 33 44")
        self.assertTrue(StudentCourse.objects.filter(student=student, course=self.course).exists())

        # First view shows one-time credentials box; second view hides it
        detail1 = ac.get(r["Location"])
        self.assertContains(detail1, "data-copy-creds")
        self.assertContains(detail1, student.username)
        detail2 = ac.get(r["Location"])
        self.assertNotContains(detail2, "data-copy-creds")

    def test_telegram_notification_service_and_admin_test_endpoint(self):
        from unittest.mock import MagicMock, patch
        from accounts.models import PlatformSetting
        from core.telegram import format_lead_message, send_telegram_message
        from landing.models import LandingLead

        lead = LandingLead.objects.create(name="<b>Test</b> & Co", phone="+998 90 111 22 33", course="Logistika")
        msg = format_lead_message(lead)
        self.assertIn("&lt;b&gt;Test&lt;/b&gt; &amp; Co", msg)

        cfg = PlatformSetting.get()
        cfg.telegram_bot_token = "123456:TESTTOKEN"
        cfg.telegram_chat_id = "987654321"
        cfg.save()

        mock_resp = MagicMock(ok=True, status_code=200)
        with patch("core.telegram.requests.post", return_value=mock_resp) as m_post:
            ok, detail = send_telegram_message(msg, async_send=False)
            self.assertTrue(ok)
            self.assertEqual(detail, "ok")
            m_post.assert_called_once()

            ac = Client()
            self.assertTrue(ac.login(username="qa_admin2", password="StrongPassword123!"))
            r = ac.post(reverse("panel:telegram_test"))
            self.assertEqual(r.status_code, 302)

        tc = Client()
        self.assertTrue(tc.login(username="qa_teacher", password="StrongPassword123!"))
        self.assertEqual(tc.post(reverse("panel:telegram_test")).status_code, 403)

    def test_lesson_sidebar_playlist_and_upload_progress_attrs(self):
        from courses.models import StudentCourse

        StudentCourse.objects.create(student=self.student, course=self.course)
        sc = Client()
        self.assertTrue(sc.login(username="qa_student2", password="StrongPassword123!"))
        r = sc.get(reverse("portal:lesson", args=[self.l1.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "playlist-card")
        self.assertContains(r, "L1")
        self.assertContains(r, "L2")
        self.assertContains(r, "0 / 2")

        # Complete L1 -> playlist updates to 1 / 2
        sc.post(reverse("portal:lesson_complete", args=[self.l1.pk]))
        r2 = sc.get(reverse("portal:lesson", args=[self.l2.pk]))
        self.assertContains(r2, "1 / 2")

        # Staff upload forms include data-upload-progress
        ac = Client()
        self.assertTrue(ac.login(username="qa_admin2", password="StrongPassword123!"))
        self.assertContains(ac.get(reverse("panel:lesson_create", args=[self.tb.pk])), "data-upload-progress")
        self.assertContains(ac.get(reverse("panel:lesson_detail", args=[self.l1.pk])), "data-upload-progress")

    def test_interactive_telegram_bot_enrollment_and_admin_commands(self):
        from accounts.models import Notification, PlatformSetting
        from core.bot import BTN_CONTACT, BTN_COURSES, BTN_ENROLL, TelegramBotHandler
        from landing.models import LandingCourse, LandingLead

        cfg = PlatformSetting.get()
        cfg.telegram_bot_token = "9999:FAKE"
        cfg.telegram_chat_id = "777000"
        cfg.save()

        sent = []

        def fake_sender(chat_id, text, reply_markup=None):
            sent.append((str(chat_id), text, reply_markup))
            return True

        bot = TelegramBotHandler(token="9999:FAKE", sender=fake_sender)
        user_chat = 555111
        course = LandingCourse.objects.filter(is_active=True).first()

        # /start, courses, contact
        bot.handle_update({"message": {"chat": {"id": user_chat}, "text": "/start"}})
        self.assertIn("xuş kelibsiz", sent[-1][1])
        bot.handle_update({"message": {"chat": {"id": user_chat}, "text": BTN_COURSES}})
        self.assertIn(course.title, sent[-1][1])
        bot.handle_update({"message": {"chat": {"id": user_chat}, "text": BTN_CONTACT}})
        self.assertIn("Telefon", sent[-1][1])

        # Enrollment wizard: course -> name -> shared contact
        bot.handle_update({"message": {"chat": {"id": user_chat}, "text": BTN_ENROLL}})
        bot.handle_update({"message": {"chat": {"id": user_chat}, "text": course.title}})
        bot.handle_update({"message": {"chat": {"id": user_chat}, "text": "Bobur Rahimov"}})
        bot.handle_update({
            "message": {
                "chat": {"id": user_chat},
                "contact": {"phone_number": "998931112233"},
            }
        })

        lead = LandingLead.objects.filter(name="Bobur Rahimov", source="telegram_bot").first()
        self.assertIsNotNone(lead)
        self.assertEqual(lead.phone, "+998 93 111 22 33")
        self.assertEqual(lead.course, course.title)
        self.assertTrue(Notification.objects.filter(user=self.admin, message__contains="Bobur Rahimov").exists())
        self.assertTrue(any(cid == "777000" and "Bobur Rahimov" in txt for cid, txt, _ in sent))

        # /myid and /stats (blocked for user, allowed for admin)
        bot.handle_update({"message": {"chat": {"id": user_chat}, "text": "/myid"}})
        self.assertIn("555111", sent[-1][1])
        bot.handle_update({"message": {"chat": {"id": user_chat}, "text": "/stats"}})
        self.assertIn("faqat Super Admin", sent[-1][1])
        bot.handle_update({"message": {"chat": {"id": 777000}, "text": "/stats"}})
        self.assertIn("Jonli statistika", sent[-1][1])
        self.assertIn("Bobur Rahimov", sent[-1][1])

    def test_django_admin_registers_all_models_and_protects_access(self):
        # Superuser can access /admin/ and key model changelists
        ac = Client()
        self.assertTrue(ac.login(username="qa_admin2", password="StrongPassword123!"))
        for path in (
            "/admin/",
            "/admin/accounts/platformsetting/",
            "/admin/accounts/user/",
            "/admin/courses/course/",
            "/admin/lessons/lesson/",
            "/admin/quizzes/test/",
            "/admin/landing/landingpagesetting/",
            "/admin/landing/landinglead/",
        ):
            r = ac.get(path)
            self.assertEqual(r.status_code, 200, f"Django admin failed for {path}")

        # Student & non-staff teacher redirected to admin login (302)
        sc = Client()
        self.assertTrue(sc.login(username="qa_student2", password="StrongPassword123!"))
        self.assertEqual(sc.get("/admin/").status_code, 302)
        tc = Client()
        self.assertTrue(tc.login(username="qa_teacher", password="StrongPassword123!"))
        self.assertEqual(tc.get("/admin/").status_code, 302)
