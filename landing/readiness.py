"""Saytni ochishdan oldingi tekshiruv: namuna (o'ylab topilgan) ma'lumot va to'ldirilmagan sozlamalarni topadi."""
from django.conf import settings
from django.db.models import Q
from django.urls import reverse

from accounts.models import PlatformSetting, User
from core.i18n import translate as _
from core.telegram import get_telegram_config
from crm.models import Branch

from .models import LandingCourse, LandingInstructor, LandingPageSetting, LandingTestimonial

# Dastlabki migratsiyalar qo'shgan namuna yozuvlar. Admin tahrirlasa, qiymat mos kelmay qoladi va ro'yxatdan chiqadi.
SAMPLE_TEACHERS = {
    "Azizbek Karimov": "Logistika eksperti", "Dilnoza Abdullayeva": "Supply Chain mutaxassisi",
    "Sardor To'xtayev": "Transport logistikasi", "Malika Raxmatova": "Omborxona boshqaruvi"}
SAMPLE_QUOTES = {
    "Azizbek Karimov": "Kurslar juda sifatli o'tdi. Hozir logistika sohasida ishlayapman!",
    "Dilshoda Abdullayeva": "O'qituvchilar professional, darslar juda qiziqarli!",
    "Sardorbek Yo'ldoshev": "Bu kurs mening kareramni o'zgartirdi!"}
SAMPLE_COURSES = {"Transport logistikasi", "Xalqaro yuk tashish", "Omborxona boshqaruvi", "Supply Chain Management"}
STATS = (("about_stat1_value", "about_stat1_label"), ("about_stat2_value", "about_stat2_label"),
         ("about_stat3_value", "about_stat3_label"), ("hero_stat_value", "hero_stat_text"))


def is_sample(setting, field):
    return getattr(setting, field) == LandingPageSetting._meta.get_field(field).default


def sample_teachers():
    return [x for x in LandingInstructor.objects.filter(is_active=True) if SAMPLE_TEACHERS.get(x.name) == x.role]


def sample_testimonials():
    return [x for x in LandingTestimonial.objects.filter(is_active=True) if SAMPLE_QUOTES.get(x.name) == x.quote]


def sample_stats(setting):
    """Dastlabki raqamlar (850+ bitiruvchi, 94%...): tasdiqlanmaguncha namuna hisoblanadi."""
    return [(v, lab) for v, lab in STATS if getattr(setting, v) and is_sample(setting, v) and is_sample(setting, lab)]


def checks():
    """[{title, detail, url, ok, must}] — must: sayt ochilishidan oldin shart."""
    s, cfg = LandingPageSetting.get(), PlatformSetting.get()
    token, chat = get_telegram_config()
    texts, bot = reverse("panel:landing_settings"), reverse("panel:bot_settings")
    teachers, quotes, stats = sample_teachers(), sample_testimonials(), sample_stats(s)
    courses = list(LandingCourse.objects.filter(is_active=True))
    priced = [c for c in courses if c.title in SAMPLE_COURSES]
    demo = User.objects.filter(username__startswith="demo_", is_active=True).count()
    rows = []

    def add(ok, must, title, good, bad, url):
        rows.append({"ok": bool(ok), "must": must, "title": title, "detail": good if ok else bad, "url": url})

    add(not stats, True, _("Raqamlar"), _("Namuna raqam yo'q."),
        _("Namuna raqamlar ko'rinib turibdi: {list}. Haqiqiysini yozing yoki yashiring.",
          list=", ".join(getattr(s, v) for v, _lab in stats)), texts)
    add(not teachers, True, _("Ustozlar"), _("Namuna ustoz yo'q."),
        _("Namuna ustozlar ko'rinib turibdi: {list}.", list=", ".join(x.name for x in teachers)),
        reverse("panel:landing_instructors"))
    add(not quotes, True, _("Fikrlar"), _("Namuna fikr yo'q."),
        _("Namuna fikrlar ko'rinib turibdi: {list}.", list=", ".join(x.name for x in quotes)),
        reverse("panel:landing_testimonials"))
    add(not is_sample(s, "phone"), True, _("Telefon raqami"), s.phone,
        _("Namuna raqam turibdi: {phone}.", phone=s.phone), texts)
    add(not is_sample(s, "address"), True, _("Manzil"), s.address, _("Namuna manzil turibdi."), texts)
    add(not priced, False, _("Kurslar va narxlar"), _("Kurslar o'zgartirilgan."),
        _("Dastlabki kurslar: {list}. Narxi va muddati to'g'riligini tekshiring.", list=", ".join(c.title for c in priced)),
        reverse("panel:landing_courses"))
    add(s.socials, False, _("Ijtimoiy tarmoqlar"), ", ".join(x["label"] for x in s.socials),
        _("Instagram va Telegram sahifangiz havolasini kiriting."), texts)
    add(cfg.site_url.startswith("https://"), True, _("Sayt manzili"), cfg.site_url,
        _("https:// bilan boshlanadigan domenni kiriting: bot, QR kod va Google shu manzildan foydalanadi."), bot)
    add(token and chat, True, _("Telegram bot"), _("Bot ulangan."), _("Bot tokeni yoki Chat ID kiritilmagan."), bot)
    no_point = list(Branch.objects.filter(is_active=True).filter(Q(latitude=None) | Q(longitude=None) | Q(address="")))
    add(not no_point, True, _("Filiallar joylashuvi"), _("Hamma filialning manzili va xaritadagi joyi kiritilgan."),
        _("Manzili yoki xaritadagi joyi yo'q: {list}. Busiz bot filial lokatsiyasini yubora olmaydi.",
          list=", ".join(b.name for b in no_point)),
        reverse("panel:crm_branch_edit", args=[no_point[0].pk]) if no_point else "")
    add(not demo, True, _("Sinov akkauntlari"), _("Sinov akkaunti yo'q."),
        _("{n} ta sinov akkaunti (demo_...) faol. Ularning paroli hammaga ma'lum, nofaol qiling.", n=demo), "")
    rows[-1]["demo"] = bool(demo)
    add(not settings.DEBUG, True, _("Server rejimi"), _("Ishchi rejim yoqilgan."),
        _("Sinov rejimi yoqilgan (LMS_DEBUG=1). Serverda LMS_DEBUG=0 bo'lishi kerak."), "")
    return rows


def disable_demo(actor):
    """Paroli hammaga ma'lum bo'lgan sinov akkauntlarini nofaol qiladi (o'zi kirib turgan akkauntdan tashqari)."""
    users = list(User.objects.filter(username__startswith="demo_", is_active=True).exclude(pk=actor.pk))
    for u in users:
        u.is_active = False
        u.save(update_fields=["is_active"])
    return len(users)


def hide_samples():
    """Namuna ustoz, fikr va raqamlarni saytdan olib turadi. Yozuvlar o'chmaydi, qayta yoqish mumkin."""
    s = LandingPageSetting.get()
    teachers, quotes, stats = sample_teachers(), sample_testimonials(), sample_stats(s)
    LandingInstructor.objects.filter(pk__in=[x.pk for x in teachers]).update(is_active=False)
    LandingTestimonial.objects.filter(pk__in=[x.pk for x in quotes]).update(is_active=False)
    for v, _lab in stats:
        setattr(s, v, "")
    if stats:
        s.save(update_fields=[v for v, _lab in stats])
    return len(teachers) + len(quotes) + len(stats)
