from django.db import migrations


def seed_landing(apps, schema_editor):
    Setting = apps.get_model("landing", "LandingPageSetting")
    Course = apps.get_model("landing", "LandingCourse")
    Instructor = apps.get_model("landing", "LandingInstructor")
    Testimonial = apps.get_model("landing", "LandingTestimonial")
    Slide = apps.get_model("landing", "LandingSlide")
    Gallery = apps.get_model("landing", "LandingGalleryImage")
    FAQ = apps.get_model("landing", "LandingFAQ")

    Setting.objects.update_or_create(
        singleton=1,
        defaults={
            "hero_card_image_url": "https://images.unsplash.com/photo-1601584115197-04ecc0da31d7?auto=format&fit=crop&w=1000&q=85",
            "about_image_url": "https://images.unsplash.com/photo-1578575437130-527eed3abbec?auto=format&fit=crop&w=1800&q=75",
            "cta_image_url": "https://images.unsplash.com/photo-1578575437130-527eed3abbec?auto=format&fit=crop&w=1600&q=80",
        },
    )

    courses = [
        {
            "title": "Transport logistikasi",
            "description": "Avtomobil va temir yo'l transportida yuk tashish jarayonlarini rejalashtirish, marshrutlarni optimallashtirish va xalqaro yuk xatlari bilan ishlashni mukammal o'rganasiz.",
            "image_url": "https://images.unsplash.com/photo-1519003722824-194d4455a60c?auto=format&fit=crop&w=900&q=80",
            "icon": "truck",
            "duration": "2 oy • Amaliy",
            "format": "Oflayn / Onlayn",
            "price": "1 200 000 so'm",
            "modules": "Yuk tashish turlari va transport vositalarini tanlash\nCMR, TIR, Invoice va bojxona hujjatlari bilan ishlash\nATI.SU va xalqaro logistika birjalarida ishlash amaliyoti\nMijozlar va haydovchilar bilan muzokara olib borish",
            "order": 1,
        },
        {
            "title": "Xalqaro yuk tashish",
            "description": "Eksport-import operatsiyalari, Incoterms 2020 qoidalari, multimodal tashishlar va xalqaro shartnomalar tuzish bo'yicha chuqurlashtirilgan amaliy kurs.",
            "image_url": "https://images.unsplash.com/photo-1494412574643-ff11b0a5c1c3?auto=format&fit=crop&w=900&q=80",
            "icon": "plane",
            "duration": "2.5 oy • Amaliy",
            "format": "Oflayn / Onlayn",
            "price": "1 400 000 so'm",
            "modules": "Incoterms 2020 barcha shartlari va javobgarlik taqsimoti\nDengiz va avia yuk tashish (FCL, LCL, Air Waybill)\nXalqaro bojxona tartib-taomillari va sertifikatlash\nReal eksport-import keyslari ustida amaliyot",
            "order": 2,
        },
        {
            "title": "Omborxona boshqaruvi",
            "description": "Zamonaviy ombor logistikasi, WMS dasturlari, tovarlarni joylashtirish, inventarizatsiya va ombor samaradorligini oshirish tizimlari.",
            "image_url": "https://images.unsplash.com/photo-1553413077-190dd305871c?auto=format&fit=crop&w=900&q=80",
            "icon": "warehouse",
            "duration": "1.5 oy • Amaliy",
            "format": "Oflayn",
            "price": "1 100 000 so'm",
            "modules": "Ombor zonalarini tashkil etish va ABC/XYZ tahlil\nWMS tizimlari va shtrix-kodlash texnologiyalari\nInventarizatsiya va zaxiralarni boshqarish\nOmbor xavfsizligi va yuk ortish-tushirish standartlari",
            "order": 3,
        },
        {
            "title": "Supply Chain Management",
            "description": "Xomashyodan tortib yakuniy iste'molchigacha bo'lgan butun ta'minot zanjirini boshqarish, xarajatlarni kamaytirish va global logistika strategiyasini ishlab chiqish.",
            "image_url": "https://images.unsplash.com/photo-1451187580459-43490279c0fa?auto=format&fit=crop&w=900&q=80",
            "icon": "network",
            "duration": "3 oy • Pro",
            "format": "Oflayn / Onlayn",
            "price": "1 500 000 so'm",
            "modules": "Ta'minot zanjirini rejalashtirish va prognozlash\nYetkazib beruvchilarni tanlash va xaridlar logistikasi\nKPI ko'rsatkichlari va logistika xarajatlarini optimallashtirish\nERP tizimlari va raqamli logistika boshqaruvi",
            "order": 4,
        },
    ]
    for data in courses:
        Course.objects.get_or_create(title=data["title"], defaults=data)

    instructors = [
        ("Azizbek Karimov", "Logistika eksperti", "https://images.unsplash.com/photo-1560250097-0b93528c311a?auto=format&fit=crop&w=300&q=80", 1),
        ("Dilnoza Abdullayeva", "Supply Chain mutaxassisi", "https://images.unsplash.com/photo-1573496359142-b8d87734a5a2?auto=format&fit=crop&w=300&q=80", 2),
        ("Sardor To'xtayev", "Transport logistikasi", "https://images.unsplash.com/photo-1519085360753-af0119f7cbe7?auto=format&fit=crop&w=300&q=80", 3),
        ("Malika Raxmatova", "Omborxona boshqaruvi", "https://images.unsplash.com/photo-1580489944761-15a19d654956?auto=format&fit=crop&w=300&q=80", 4),
    ]
    for name, role, photo_url, order in instructors:
        Instructor.objects.get_or_create(name=name, defaults={"role": role, "photo_url": photo_url, "order": order})

    testimonials = [
        ("Azizbek Karimov", "Kurslar juda sifatli o'tdi. Hozir logistika sohasida ishlayapman!", "https://images.unsplash.com/photo-1507003211169-0a1dd7228f2d?auto=format&fit=crop&w=200&q=80", 1),
        ("Dilshoda Abdullayeva", "O'qituvchilar professional, darslar juda qiziqarli!", "https://images.unsplash.com/photo-1544005313-94ddf0286df2?auto=format&fit=crop&w=200&q=80", 2),
        ("Sardorbek Yo'ldoshev", "Bu kurs mening kareramni o'zgartirdi!", "https://images.unsplash.com/photo-1500648767791-00dcc994a43e?auto=format&fit=crop&w=200&q=80", 3),
    ]
    for name, quote, photo_url, order in testimonials:
        Testimonial.objects.get_or_create(name=name, defaults={"quote": quote, "photo_url": photo_url, "order": order})

    slide_urls = [
        "https://images.unsplash.com/photo-1586528116311-ad8dd3c8310d?auto=format&fit=crop&w=1920&q=80",
        "https://images.unsplash.com/photo-1494412574643-ff11b0a5c1c3?auto=format&fit=crop&w=1920&q=80",
        "https://images.unsplash.com/photo-1578575437130-527eed3abbec?auto=format&fit=crop&w=1920&q=80",
        "https://images.unsplash.com/photo-1519003722824-194d4455a60c?auto=format&fit=crop&w=1920&q=80",
        "https://images.unsplash.com/photo-1553413077-190dd305871c?auto=format&fit=crop&w=1920&q=80",
    ]
    for order, url in enumerate(slide_urls, 1):
        Slide.objects.get_or_create(order=order, defaults={"image_url": url, "alt": "Premium Logist logistika"})

    gallery = [
        ("Dengiz orqali tashish", "https://images.unsplash.com/photo-1494412574643-ff11b0a5c1c3?auto=format&fit=crop&w=1200&q=80", 1),
        ("Omborxona", "https://images.unsplash.com/photo-1553413077-190dd305871c?auto=format&fit=crop&w=800&q=80", 2),
        ("Avtotransport", "https://images.unsplash.com/photo-1519003722824-194d4455a60c?auto=format&fit=crop&w=800&q=80", 3),
    ]
    for caption, url, order in gallery:
        Gallery.objects.get_or_create(caption=caption, defaults={"image_url": url, "order": order})

    faqs = [
        ("Onlayn o'qisa bo'ladimi?", "Transport logistikasi, Xalqaro yuk tashish va Supply Chain kurslari oflayn yoki onlayn. Omborxona boshqaruvi faqat oflayn.", 1),
        ("Kurs qancha davom etadi?", "Yo'nalishga qarab 1,5 oydan 3 oygacha.", 2),
        ("Qanday yozilaman?", '"Kursga yozilish" tugmasi orqali ariza qoldiring yoki qo\'ng\'iroq qiling.', 3),
    ]
    for question, answer, order in faqs:
        FAQ.objects.get_or_create(question=question, defaults={"answer": answer, "order": order})


class Migration(migrations.Migration):

    dependencies = [
        ("landing", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(seed_landing, migrations.RunPython.noop),
    ]
