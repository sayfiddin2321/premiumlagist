import json
import re

from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import PlatformSetting, User
from landing import readiness
from landing.models import LandingCourse, LandingInstructor, LandingNews, LandingPageSetting


class SeoTests(TestCase):
    def setUp(self):
        PlatformSetting.get()
        PlatformSetting.objects.update(site_url="https://premium.example")
        self.course = LandingCourse.objects.filter(is_active=True).first()

    def ld(self, html):
        return json.loads(re.search(r'application/ld\+json">(.*?)</script>', html, re.S).group(1))

    def test_home_meta(self):
        html = self.client.get("/?utm_source=ig").content.decode()
        self.assertIn('<link rel="canonical" href="https://premium.example/">', html)
        self.assertIn('property="og:image" content="https://premium.example/static/img/og', html)
        org = self.ld(html)["@graph"][0]
        self.assertEqual(org["@type"], "EducationalOrganization")
        self.assertNotIn("telephone", org)  # namuna raqam Google'ga berilmaydi
        self.assertEqual(html.count('name="description"'), 1)

    def test_json_ld_cannot_break_out(self):
        LandingCourse.objects.filter(pk=self.course.pk).update(title="A</script><script>alert(1)</script>")
        html = self.client.get(reverse("landing:course", args=[self.course.pk])).content.decode()
        self.assertNotIn("<script>alert(1)", html)
        self.assertEqual(self.ld(html)["@graph"][1]["@type"], "Course")

    def test_sitemap_and_robots(self):
        n = LandingNews.objects.create(title="Yangi", summary="s", body="b")
        hidden = LandingCourse.objects.create(title="Yopiq", is_active=False)
        xml = self.client.get("/sitemap.xml")
        self.assertEqual(xml["Content-Type"], "application/xml; charset=utf-8")
        self.assertContains(xml, f"https://premium.example/yangilik/{n.pk}/")
        self.assertContains(xml, f"/kurs/{self.course.pk}/")
        self.assertNotContains(xml, f"/kurs/{hidden.pk}/")
        robots = self.client.get("/robots.txt").content.decode()
        self.assertIn("Disallow: /panel/", robots)
        self.assertIn("Sitemap: https://premium.example/sitemap.xml", robots)


class ReadinessTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="boss", password="x", role=User.ROLE_ADMIN)
        self.client.force_login(self.admin)
        self.url = reverse("panel:landing_readiness")

    def test_samples_are_found_hidden_and_restorable(self):
        self.assertTrue(readiness.sample_teachers())
        self.assertContains(self.client.get("/"), "850+")
        self.assertEqual(self.client.get(self.url).status_code, 200)
        self.client.post(self.url)
        self.assertFalse(readiness.sample_teachers() or readiness.sample_testimonials()
                         or readiness.sample_stats(LandingPageSetting.get()))
        self.assertNotContains(self.client.get("/"), "850+")
        self.assertEqual(LandingInstructor.objects.count(), 4)  # o'chmagan, faqat yashirilgan

    def test_real_content_is_untouched(self):
        LandingInstructor.objects.filter(name="Azizbek Karimov").update(role="Bosh ustoz, 12 yil tajriba")
        LandingPageSetting.get()
        LandingPageSetting.objects.update(about_stat1_value="312")
        self.client.post(self.url)
        self.assertTrue(LandingInstructor.objects.get(name="Azizbek Karimov").is_active)
        self.assertEqual(LandingPageSetting.get().about_stat1_value, "312")

    @override_settings(DEBUG=False)
    def test_demo_accounts_flagged_and_admin_only(self):
        User.objects.create_user(username="demo_admin", password="x", role=User.ROLE_ADMIN)
        row = next(r for r in readiness.checks() if "demo_" in r["detail"])
        self.assertFalse(row["ok"])
        self.client.force_login(User.objects.create_user(username="t", password="x", role=User.ROLE_TEACHER))
        self.assertNotEqual(self.client.get(self.url).status_code, 200)
