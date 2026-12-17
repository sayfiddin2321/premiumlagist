import os
import tempfile

from django.forms import model_to_dict
from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from landing.models import (
    DEFAULT_ABOUT_IMAGE_URL,
    DEFAULT_CTA_IMAGE_URL,
    DEFAULT_HERO_CARD_IMAGE_URL,
    LandingCourse,
    LandingLead,
    LandingPageSetting,
    NewsletterSubscriber,
)


PW = "Str0ng-Pass-123"


class LandingPublic(TestCase):
    def test_public_landing_and_lead_submission(self):
        setting = LandingPageSetting.get()
        setting.brand_name = "Test Premium"
        setting.hero_stat_subtext = "Mahalliy va xalqaro kompaniyalarda"
        setting.save(update_fields=["brand_name", "hero_stat_subtext"])
        course = LandingCourse.objects.create(
            title="Test Course",
            card_description="Test card description",
            description="Test description",
            duration="1 oy",
            format="Onlayn",
            price="100 000",
            modules="Modul 1\nModul 2",
        )

        response = self.client.get(reverse("landing:home"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Test Premium")
        self.assertContains(response, "Test Course")
        self.assertContains(response, "Test card description")
        self.assertContains(response, "Mahalliy va xalqaro kompaniyalarda")

        response = self.client.post(reverse("landing:lead_submit"), {
            "name": "Test Student",
            "phone": "+998 90 123 45 67",
            "course": course.title,
            "source": "test",
        })
        self.assertEqual(response.status_code, 302)
        lead = LandingLead.objects.get(name="Test Student")
        self.assertEqual(lead.course, course.title)

        before = LandingLead.objects.count()
        self.client.post(reverse("landing:lead_submit"), {
            "name": "Bad Phone",
            "phone": "123",
            "course": course.title,
        })
        self.assertEqual(LandingLead.objects.count(), before)

    def test_newsletter_submission(self):
        response = self.client.post(reverse("landing:newsletter_submit"), {"email": "test@example.com"})
        self.assertEqual(response.status_code, 302)
        self.assertTrue(NewsletterSubscriber.objects.filter(email="test@example.com").exists())

    def test_missing_landing_images_use_defaults(self):
        setting = LandingPageSetting.get()
        setting.hero_card_image_url = ""
        setting.about_image_url = ""
        setting.cta_image_url = ""
        setting.save(update_fields=["hero_card_image_url", "about_image_url", "cta_image_url"])

        self.assertEqual(setting.hero_card_image_src, DEFAULT_HERO_CARD_IMAGE_URL)
        self.assertEqual(setting.about_image_src, DEFAULT_ABOUT_IMAGE_URL)
        self.assertEqual(setting.cta_image_src, DEFAULT_CTA_IMAGE_URL)

    def test_public_landing_media_is_anonymous(self):
        with tempfile.TemporaryDirectory() as media_root:
            landing_dir = os.path.join(media_root, "landing")
            os.makedirs(landing_dir)
            with open(os.path.join(landing_dir, "test.jpg"), "wb") as image:
                image.write(b"landing-image")

            with self.settings(MEDIA_ROOT=media_root):
                response = self.client.get(
                    reverse("media", kwargs={"path": "landing/test.jpg"})
                )
                self.assertEqual(response.status_code, 200)
                self.assertEqual(b"".join(response.streaming_content), b"landing-image")

                protected = self.client.get(
                    reverse("media", kwargs={"path": "covers/test.jpg"})
                )
                self.assertEqual(protected.status_code, 302)


class LandingAdmin(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser("boss", password=PW)
        self.client.login(username="boss", password=PW)

    def test_admin_can_edit_settings_and_course(self):
        response = self.client.get(reverse("panel:landing_settings"))
        self.assertEqual(response.status_code, 200)

        setting = LandingPageSetting.get()
        data = model_to_dict(setting)
        for field in ("hero_card_image", "logo_image", "about_image", "cta_image"):
            data.pop(field, None)
        data["brand_name"] = "New Brand"
        data["hero_title"] = "New hero"
        response = self.client.post(reverse("panel:landing_settings"), data)
        self.assertEqual(response.status_code, 302)
        setting.refresh_from_db()
        self.assertEqual(setting.brand_name, "New Brand")
        self.assertEqual(setting.hero_title, "New hero")

        response = self.client.post(reverse("panel:landing_course_create"), {
            "title": "New Course",
            "description": "Description",
            "image_url": "",
            "icon": "truck",
            "duration": "2 oy",
            "format": "Oflayn",
            "price": "1 000 000",
            "modules": "Module 1\nModule 2",
            "order": 10,
            "is_active": "on",
        })
        self.assertEqual(response.status_code, 302)
        course = LandingCourse.objects.get(title="New Course")
        self.assertEqual(course.modules_list, ["Module 1", "Module 2"])
