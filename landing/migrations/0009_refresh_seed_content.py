"""Eski (yuk mashinasi rasmli) namunaviy kontentni ta'lim uslubiga almashtiradi.

Faqat dastlabki namuna qiymatlari o'zgaradi — admin o'zi tahrirlagan matn va rasmlarga tegilmaydi.
"""
from django.db import migrations

OLD_IMG = "https://images.unsplash.com/"

SETTING = {
    "hero_title": ("Logistika kelajagini", "Bilim va kasb"),
    "hero_accent": ("boshlang", "bir platformada"),
    "hero_subtitle": (
        "Premium Logist Andijon - logistika sohasida amaliy bilim va zamonaviy kasb egallash imkoniyati!",
        "Logistika, matematika, ingliz tili, ona tili va kimyo: amaliy darslar, onlayn testlar va sertifikat."),
    "course_section_title": ("Logistika sohasining eng zamonaviy yo'nalishlari", "O'zingizga mos yo'nalishni tanlang"),
    "gallery_title": ("Logistika ichkaridan", "O'quv jarayonidan lavhalar"),
    "footer_copyright": ("© 2025 Premium Logist Andijon. Barcha huquqlar himoyalangan.",
                         "Premium Logist Andijon. Barcha huquqlar himoyalangan."),
}


def forward(apps, schema_editor):
    Setting = apps.get_model("landing", "LandingPageSetting")
    for s in Setting.objects.all():
        for field, (old, new) in SETTING.items():
            if getattr(s, field) == old:
                setattr(s, field, new)
        for field in ("hero_card_image_url", "about_image_url", "cta_image_url"):
            if getattr(s, field).startswith(OLD_IMG):
                setattr(s, field, "")
        s.save()
    for name, field in (("LandingCourse", "image_url"), ("LandingInstructor", "photo_url"),
                        ("LandingTestimonial", "photo_url")):
        apps.get_model("landing", name).objects.filter(**{f"{field}__startswith": OLD_IMG}).update(**{field: ""})
    # Rasmsiz slayd va galereya elementi ma'nosiz: faqat o'zgartirilmagan namunalar olib tashlanadi.
    for name in ("LandingSlide", "LandingGalleryImage"):
        apps.get_model("landing", name).objects.filter(image="", image_url__startswith=OLD_IMG).delete()
    Course = apps.get_model("landing", "LandingCourse")
    Subject = apps.get_model("crm", "Subject")
    logistics = Subject.objects.filter(icon="logistics").first()
    icons = {"Transport logistikasi": "network", "Xalqaro yuk tashish": "plane", "Omborxona boshqaruvi": "warehouse",
             "Supply Chain Management": "logistics"}
    for title, icon in icons.items():
        qs = Course.objects.filter(title=title)
        qs.filter(icon="truck").update(icon=icon)
        if logistics:
            qs.filter(subject__isnull=True).update(subject=logistics)


class Migration(migrations.Migration):
    dependencies = [("landing", "0008_landinglead_answers_landinglead_contacted_at_and_more"),
                    ("crm", "0002_botuser_integrationlog_leadform")]
    operations = [migrations.RunPython(forward, migrations.RunPython.noop)]
