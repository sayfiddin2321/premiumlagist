from django.db import migrations


def seed_exact_content(apps, schema_editor):
    Setting = apps.get_model("landing", "LandingPageSetting")
    Course = apps.get_model("landing", "LandingCourse")

    setting = Setting.objects.filter(singleton=1).first()
    if setting:
        setting.hero_stat_subtext = "Mahalliy va xalqaro kompaniyalarda"
        setting.about_text = (
            "Andijon shahridagi birinchi ixtisoslashtirilgan zamonaviy logistika akademiyasi. "
            "Biz o'quvchilarga xalqaro yuk tashish (Avto, Avia, Temir yo'l, Dengiz), "
            "bojxona rasmiylashtiruvi, Incoterms 2020 va zamonaviy dispatch/SCM tizimlarini "
            "real keyslar asosida o'rgatamiz."
        )
        setting.save(update_fields=["hero_stat_subtext", "about_text"])

    descriptions = {
        "Transport logistikasi": "Transport tizimlari va logistika jarayonlari",
        "Xalqaro yuk tashish": "Eksport-import va xalqaro logistika",
        "Omborxona boshqaruvi": "Omborxona tizimi va inventarizatsiya",
        "Supply Chain Management": "Ta'minot zanjiri boshqaruvi",
    }
    for title, card_description in descriptions.items():
        Course.objects.filter(title=title).update(card_description=card_description)


class Migration(migrations.Migration):

    dependencies = [
        ("landing", "0004_landingcourse_card_description_and_more"),
    ]

    operations = [
        migrations.RunPython(seed_exact_content, migrations.RunPython.noop),
    ]
