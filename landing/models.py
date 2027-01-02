import hashlib
import secrets

from django.db import models
from django.utils import timezone

from core.validators import FileValidator, UploadTo


DEFAULT_HERO_CARD_IMAGE_URL = "/static/img/photo/lecture-2560.webp"
DEFAULT_ABOUT_IMAGE_URL = "/static/img/photo/study-2560.webp"
DEFAULT_CTA_IMAGE_URL = "/static/img/photo/study-2560.webp"


class LandingPageSetting(models.Model):
    singleton = models.PositiveSmallIntegerField(default=1, unique=True, editable=False)
    brand_name = models.CharField(max_length=80, default="Premium Logist")
    brand_city = models.CharField(max_length=80, default="ANDIJON")
    hero_title = models.CharField(max_length=160, default="Bilim va kasb")
    hero_accent = models.CharField(max_length=80, default="bir platformada")
    hero_subtitle = models.CharField(
        max_length=255,
        default="Logistika, matematika, ingliz tili, ona tili va kimyo: amaliy darslar, onlayn testlar va sertifikat.",
    )
    hero_primary_label = models.CharField(max_length=80, default="Kurslarni ko'rish")
    hero_secondary_label = models.CharField(max_length=80, default="Biz haqimizda")
    hero_feature_1 = models.CharField(max_length=80, default="Amaliy ta'lim")
    hero_feature_2 = models.CharField(max_length=80, default="Tajribali ustozlar")
    hero_feature_3 = models.CharField(max_length=80, default="Ishga yo'llanma")
    hero_card_title = models.CharField(max_length=100, default="Global Logistika")
    hero_card_subtitle = models.CharField(max_length=100, default="Avto - Avia - Dengiz")
    hero_stat_value = models.CharField(max_length=20, blank=True, default="94%")
    hero_stat_text = models.CharField(max_length=180, default="Ish bilan ta'minlash ko'rsatkichi")
    hero_stat_subtext = models.CharField(
        max_length=180, default="Mahalliy va xalqaro kompaniyalarda"
    )
    hero_card_image = models.ImageField(
        upload_to=UploadTo("landing/hero"), blank=True, validators=[FileValidator("image")]
    )
    hero_card_image_url = models.URLField(blank=True)
    logo_image = models.ImageField(
        upload_to=UploadTo("landing/logo"), blank=True, validators=[FileValidator("image")]
    )
    logo_image_url = models.URLField(blank=True)

    course_section_label = models.CharField(max_length=100, default="Bizning kurslarimiz")
    course_section_title = models.CharField(
        max_length=180, default="O'zingizga mos yo'nalishni tanlang"
    )
    why_section_label = models.CharField(max_length=100, default="Nega aynan")
    why_section_title = models.CharField(max_length=100, default="Premium Logist?")
    why_section_text = models.CharField(
        max_length=255,
        default="Biz bilan siz nafaqat bilim olasiz, balki muvaffaqiyatli kasb egasiga aylanasiz!",
    )
    advantage_1 = models.CharField(max_length=100, default="Amaliy darslar")
    advantage_2 = models.CharField(max_length=100, default="Tajribali ustozlar")
    advantage_3 = models.CharField(max_length=100, default="Ishga yo'llanma")
    advantage_4 = models.CharField(max_length=100, default="Xalqaro sertifikat")
    advantage_5 = models.CharField(max_length=100, default="Zamonaviy dastur")

    instructors_section_label = models.CharField(max_length=100, default="Bizning ustozlarimiz")
    instructors_section_title = models.CharField(max_length=180, default="Soha mutaxassislari siz uchun")
    testimonials_section_label = models.CharField(max_length=100, default="Bitiruvchilar fikri")
    testimonials_section_title = models.CharField(max_length=180, default="Biz bilan o'qiganlar mamnun!")
    testimonials_section_text = models.CharField(
        max_length=255,
        default="Premium Logist Andijon - muvaffaqiyat sari ishonchli yo'l.",
    )
    steps_section_title = models.CharField(max_length=180, default="O'qish qanday boshlanadi?")
    steps_section_text = models.CharField(
        max_length=255, default="Juda oddiy 3 qadamda orzuingiz sari yaqinlashasiz!"
    )
    step1_title = models.CharField(max_length=100, default="Ariza qoldiring")
    step1_text = models.CharField(max_length=255, default="Onlayn yoki oflayn tarzda ariza qoldiring")
    step2_title = models.CharField(max_length=100, default="Kursga yoziling")
    step2_text = models.CharField(max_length=255, default="Qulay shartlarda kursga qabul qilining")
    step3_title = models.CharField(max_length=100, default="Bilim oling va rivojlaning")
    step3_text = models.CharField(max_length=255, default="Yangi imkoniyatlar eshigini oching")
    gallery_title = models.CharField(max_length=180, default="O'quv jarayonidan lavhalar")
    compare_title = models.CharField(max_length=180, default="Kurslarni solishtiring")
    faq_title = models.CharField(max_length=180, default="Ko'p so'raladigan savollar")

    about_title = models.CharField(max_length=180, default="Premium Logist Andijon")
    about_text = models.TextField(
        default="Andijondagi zamonaviy o'quv markazi: logistika va umumta'lim fanlari bo'yicha amaliy ta'lim.",
    )
    about_image = models.ImageField(
        upload_to=UploadTo("landing/about"), blank=True, validators=[FileValidator("image")]
    )
    about_image_url = models.URLField(blank=True)
    about_stat1_value = models.CharField(max_length=20, blank=True, default="850+")
    about_stat1_label = models.CharField(max_length=80, default="Bitiruvchilar")
    about_stat2_value = models.CharField(max_length=20, blank=True, default="30+")
    about_stat2_label = models.CharField(max_length=80, default="Hamkor firmalar")
    about_stat3_value = models.CharField(max_length=20, blank=True, default="100%")
    about_stat3_label = models.CharField(max_length=80, default="Amaliy darslar")

    cta_title = models.CharField(max_length=180, default="Bugun boshlang - ertaga muvaffaqiyatga erishing!")
    cta_text = models.CharField(
        max_length=255,
        default="Premium Logist Andijon kurslariga yoziling va kelajagingizni o'zgartiring.",
    )
    cta_button = models.CharField(max_length=80, default="Kursga yozilish")
    cta_image = models.ImageField(
        upload_to=UploadTo("landing/cta"), blank=True, validators=[FileValidator("image")]
    )
    cta_image_url = models.URLField(blank=True)

    phone = models.CharField(max_length=30, default="+998 93 123 45 67")
    address = models.CharField(max_length=255, default="Andijon shahri, Xalqaro logistika markazi")
    telegram_url = models.URLField(blank=True, default="https://t.me")
    instagram_url = models.URLField(blank=True, default="https://instagram.com")
    youtube_url = models.URLField(blank=True, default="https://youtube.com")
    linkedin_url = models.URLField(blank=True, default="https://linkedin.com")
    newsletter_title = models.CharField(max_length=120, default="Yangiliklardan xabardor bo'ling")
    footer_copyright = models.CharField(
        max_length=255, default="Premium Logist Andijon. Barcha huquqlar himoyalangan."
    )
    privacy_label = models.CharField(max_length=80, default="Maxfiylik siyosati")
    privacy_url = models.URLField(blank=True)
    terms_label = models.CharField(max_length=80, default="Foydalanish shartlari")
    terms_url = models.URLField(blank=True)
    enroll_title = models.CharField(max_length=120, default="Kursga yozilish")
    enroll_text = models.CharField(
        max_length=255,
        default="Ma'lumotlaringizni qoldiring, mutaxassislarimiz tez orada siz bilan bog'lanishadi.",
    )

    @classmethod
    def get(cls):
        obj, _ = cls.objects.get_or_create(singleton=1)
        return obj

    @property
    def hero_card_image_src(self):
        return (
            self.hero_card_image.url
            if self.hero_card_image
            else self.hero_card_image_url or DEFAULT_HERO_CARD_IMAGE_URL
        )

    @property
    def brand_parts(self):
        parts = [part for part in self.brand_name.split() if part]
        return parts or ["PREMIUM", "LOGIST"]

    @property
    def phone_href(self):
        return "".join(ch for ch in self.phone if ch.isdigit() or ch == "+")

    @property
    def hero_features(self):
        return [x for x in (self.hero_feature_1, self.hero_feature_2, self.hero_feature_3) if x.strip()]

    @property
    def socials(self):
        """Faqat haqiqiy profil kiritilgan tarmoqlar (https://t.me kabi bo'sh manzillar emas)."""
        from urllib.parse import urlparse
        out = []
        for icon, label, url in (("telegram", "Telegram", self.telegram_url), ("instagram", "Instagram", self.instagram_url),
                                 ("youtube", "YouTube", self.youtube_url), ("linkedin", "LinkedIn", self.linkedin_url)):
            if url and urlparse(url).path.strip("/"):
                out.append({"icon": icon, "label": label, "url": url})
        return out

    @property
    def address_parts(self):
        parts = [part.strip() for part in self.address.split(",", 1)]
        return parts or [self.address]

    @property
    def logo_image_src(self):
        return self.logo_image.url if self.logo_image else self.logo_image_url

    @property
    def about_image_src(self):
        return (
            self.about_image.url
            if self.about_image
            else self.about_image_url or DEFAULT_ABOUT_IMAGE_URL
        )

    @property
    def cta_image_src(self):
        return (
            self.cta_image.url
            if self.cta_image
            else self.cta_image_url or DEFAULT_CTA_IMAGE_URL
        )


class LandingCourse(models.Model):
    ICONS = [
        ("logistics", "Logistika"),
        ("math", "Matematika"),
        ("english", "Ingliz tili"),
        ("language", "Ona tili"),
        ("chemistry", "Kimyo"),
        ("physics", "Fizika"),
        ("code", "Dasturlash"),
        ("book", "Ta'lim / Fan"),
        ("truck", "Transport logistikasi"),
        ("plane", "Avia"),
        ("warehouse", "Ombor"),
        ("network", "Supply Chain"),
    ]
    subject = models.ForeignKey(
        "crm.Subject", null=True, blank=True, on_delete=models.SET_NULL, related_name="landing_courses",
        verbose_name="Fan / Yo'nalish"
    )
    branch = models.ForeignKey(
        "crm.Branch", null=True, blank=True, on_delete=models.SET_NULL, related_name="landing_courses",
        verbose_name="Filial (ixtiyoriy)"
    )
    title = models.CharField(max_length=180)
    card_description = models.CharField(max_length=180, blank=True, default="")
    description = models.TextField()
    image = models.ImageField(
        upload_to=UploadTo("landing/courses"), blank=True, validators=[FileValidator("image")]
    )
    image_url = models.URLField(blank=True)
    icon = models.CharField(max_length=20, choices=ICONS, default="book")
    duration = models.CharField(max_length=80)
    format = models.CharField(max_length=80)
    price = models.CharField(max_length=80)
    modules = models.TextField(help_text="Har bir modulni yangi qatordan yozing.")
    order = models.PositiveIntegerField(default=1)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["order", "id"]

    @property
    def image_src(self):
        return self.image.url if self.image else self.image_url

    @property
    def modules_list(self):
        return [line.strip() for line in self.modules.splitlines() if line.strip()]


class LandingInstructor(models.Model):
    name = models.CharField(max_length=120)
    role = models.CharField(max_length=120)
    photo = models.ImageField(
        upload_to=UploadTo("landing/instructors"), blank=True, validators=[FileValidator("image")]
    )
    photo_url = models.URLField(blank=True)
    telegram_url = models.URLField(blank=True)
    linkedin_url = models.URLField(blank=True)
    order = models.PositiveIntegerField(default=1)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["order", "id"]

    @property
    def photo_src(self):
        return self.photo.url if self.photo else self.photo_url


class LandingTestimonial(models.Model):
    name = models.CharField(max_length=120)
    role = models.CharField(max_length=120, default="Bitiruvchi")
    quote = models.TextField()
    photo = models.ImageField(
        upload_to=UploadTo("landing/testimonials"), blank=True, validators=[FileValidator("image")]
    )
    photo_url = models.URLField(blank=True)
    rating = models.PositiveSmallIntegerField(default=5)
    order = models.PositiveIntegerField(default=1)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["order", "id"]

    @property
    def stars(self):
        return range(max(1, min(5, self.rating or 5)))

    @property
    def photo_src(self):
        return self.photo.url if self.photo else self.photo_url

    @property
    def rating_range(self):
        return range(max(0, min(5, self.rating)))


class LandingSlide(models.Model):
    image = models.ImageField(
        upload_to=UploadTo("landing/slides"), blank=True, validators=[FileValidator("image")]
    )
    image_url = models.URLField(blank=True)
    alt = models.CharField(max_length=180, blank=True)
    order = models.PositiveIntegerField(default=1)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["order", "id"]

    @property
    def image_src(self):
        return self.image.url if self.image else self.image_url


class LandingGalleryImage(models.Model):
    image = models.ImageField(
        upload_to=UploadTo("landing/gallery"), blank=True, validators=[FileValidator("image")]
    )
    image_url = models.URLField(blank=True)
    caption = models.CharField(max_length=180)
    order = models.PositiveIntegerField(default=1)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["order", "id"]

    @property
    def image_src(self):
        return self.image.url if self.image else self.image_url


class LandingFAQ(models.Model):
    question = models.CharField(max_length=255)
    answer = models.TextField()
    order = models.PositiveIntegerField(default=1)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["order", "id"]


class LandingLead(models.Model):
    STATUS = [
        ("new", "Yangi"),
        ("contacted", "Aloqaga chiqildi"),
        ("trial", "Sinov darsi"),
        ("enrolled", "O'quvchi bo'ldi"),
        ("closed", "Yopildi / Rad"),
    ]
    name = models.CharField(max_length=120)
    phone = models.CharField(max_length=30)
    course = models.CharField(max_length=180)
    branch = models.ForeignKey(
        "crm.Branch", null=True, blank=True, on_delete=models.SET_NULL, related_name="leads", verbose_name="Filial"
    )
    subject = models.ForeignKey(
        "crm.Subject", null=True, blank=True, on_delete=models.SET_NULL, related_name="leads", verbose_name="Fan"
    )
    assigned_to = models.ForeignKey(
        "accounts.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="assigned_leads",
        verbose_name="Mas'ul menejer"
    )
    form = models.ForeignKey(
        "crm.LeadForm", null=True, blank=True, on_delete=models.SET_NULL, related_name="leads", verbose_name="Lid forma"
    )
    source = models.CharField("Manba", max_length=80, blank=True)
    utm_source = models.CharField(max_length=80, blank=True)
    utm_medium = models.CharField(max_length=80, blank=True)
    utm_campaign = models.CharField(max_length=120, blank=True)
    utm_content = models.CharField(max_length=120, blank=True)
    external_id = models.CharField(max_length=120, blank=True, db_index=True)
    telegram_chat_id = models.BigIntegerField(null=True, blank=True)
    notes = models.TextField("Izoh", blank=True)
    answers = models.JSONField("Qo'shimcha javoblar", default=dict, blank=True)
    language = models.CharField("Til", max_length=5, default="uz")
    public_token = models.CharField(max_length=32, blank=True, db_index=True, editable=False)
    next_contact_at = models.DateTimeField("Keyingi aloqa vaqti", null=True, blank=True, db_index=True)
    contacted_at = models.DateTimeField("Birinchi aloqa vaqti", null=True, blank=True)
    lost_reason = models.CharField("Rad etish sababi", max_length=180, blank=True)
    converted_student = models.ForeignKey(
        "accounts.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    status = models.CharField(max_length=12, choices=STATUS, default="new", db_index=True)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.name} — {self.phone}"

    def save(self, *args, **kwargs):
        if not self.public_token:
            self.public_token = secrets.token_urlsafe(12)
            if kwargs.get("update_fields"):
                kwargs["update_fields"] = {*kwargs["update_fields"], "public_token"}
        super().save(*args, **kwargs)

    @property
    def is_overdue(self):
        return bool(self.next_contact_at and self.next_contact_at < timezone.now()
                    and self.status not in ("enrolled", "closed"))


class ContentTranslation(models.Model):
    """Bazadagi matnlar (kurs nomi, tavsif, yangilik...) uchun RU / EN tarjimalar."""
    source_hash = models.CharField(max_length=40, db_index=True)
    lang = models.CharField(max_length=5, choices=[("ru", "Русский"), ("en", "English")])
    source = models.TextField("Asl matn (o'zbekcha)")
    text = models.TextField("Tarjima", blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["source_hash", "lang"], name="uniq_content_translation")]

    @staticmethod
    def make_hash(source: str) -> str:
        from core.i18n import norm_key
        return hashlib.sha1(norm_key(source).strip().encode("utf-8")).hexdigest()

    def save(self, *args, **kwargs):
        from core.i18n import reset_content_cache
        self.source_hash = self.make_hash(self.source)
        super().save(*args, **kwargs)
        reset_content_cache()


class LandingNews(models.Model):
    """Yangiliklar va e'lonlar (maketdagi Yangiliklar bo'limi)."""
    title = models.CharField("Sarlavha", max_length=180)
    summary = models.CharField("Qisqacha matn", max_length=280, blank=True)
    body = models.TextField("To'liq matn", blank=True)
    image = models.ImageField(
        upload_to=UploadTo("landing/news"), blank=True, validators=[FileValidator("image")]
    )
    image_url = models.URLField(blank=True)
    published_at = models.DateTimeField("Sana", default=timezone.now)
    is_active = models.BooleanField("Faol", default=True)

    class Meta:
        ordering = ["-published_at", "-id"]

    @property
    def image_src(self):
        return self.image.url if self.image else self.image_url


class NewsletterSubscriber(models.Model):
    email = models.EmailField(unique=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at"]
