from django.db import models
from django.utils import timezone

from core.validators import FileValidator, UploadTo


DEFAULT_HERO_CARD_IMAGE_URL = (
    "https://images.unsplash.com/photo-1601584115197-04ecc0da31d7"
    "?auto=format&fit=crop&w=1000&q=85"
)
DEFAULT_ABOUT_IMAGE_URL = (
    "https://images.unsplash.com/photo-1578575437130-527eed3abbec"
    "?auto=format&fit=crop&w=1800&q=75"
)
DEFAULT_CTA_IMAGE_URL = (
    "https://images.unsplash.com/photo-1578575437130-527eed3abbec"
    "?auto=format&fit=crop&w=1600&q=80"
)


class LandingPageSetting(models.Model):
    singleton = models.PositiveSmallIntegerField(default=1, unique=True, editable=False)
    brand_name = models.CharField(max_length=80, default="Premium Logist")
    brand_city = models.CharField(max_length=80, default="ANDIJON")
    hero_title = models.CharField(max_length=160, default="Logistika kelajagini")
    hero_accent = models.CharField(max_length=80, default="boshlang")
    hero_subtitle = models.CharField(
        max_length=255,
        default="Premium Logist Andijon - logistika sohasida amaliy bilim va zamonaviy kasb egallash imkoniyati!",
    )
    hero_primary_label = models.CharField(max_length=80, default="Kurslarni ko'rish")
    hero_secondary_label = models.CharField(max_length=80, default="Biz haqimizda")
    hero_feature_1 = models.CharField(max_length=80, default="Amaliy ta'lim")
    hero_feature_2 = models.CharField(max_length=80, default="Tajribali ustozlar")
    hero_feature_3 = models.CharField(max_length=80, default="Ishga yo'llanma")
    hero_card_title = models.CharField(max_length=100, default="Global Logistika")
    hero_card_subtitle = models.CharField(max_length=100, default="Avto - Avia - Dengiz")
    hero_stat_value = models.CharField(max_length=20, default="94%")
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
        max_length=180, default="Logistika sohasining eng zamonaviy yo'nalishlari"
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
    gallery_title = models.CharField(max_length=180, default="Logistika ichkaridan")
    compare_title = models.CharField(max_length=180, default="Kurslarni solishtiring")
    faq_title = models.CharField(max_length=180, default="Ko'p so'raladigan savollar")

    about_title = models.CharField(max_length=180, default="Premium Logist Andijon")
    about_text = models.TextField(
        default="Andijon shahridagi birinchi ixtisoslashtirilgan zamonaviy logistika akademiyasi.",
    )
    about_image = models.ImageField(
        upload_to=UploadTo("landing/about"), blank=True, validators=[FileValidator("image")]
    )
    about_image_url = models.URLField(blank=True)
    about_stat1_value = models.CharField(max_length=20, default="850+")
    about_stat1_label = models.CharField(max_length=80, default="Bitiruvchilar")
    about_stat2_value = models.CharField(max_length=20, default="30+")
    about_stat2_label = models.CharField(max_length=80, default="Hamkor firmalar")
    about_stat3_value = models.CharField(max_length=20, default="100%")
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
        max_length=255, default="© 2025 Premium Logist Andijon. Barcha huquqlar himoyalangan."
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
        ("truck", "Transport"),
        ("plane", "Avia"),
        ("warehouse", "Ombor"),
        ("network", "Supply Chain"),
    ]
    title = models.CharField(max_length=180)
    card_description = models.CharField(max_length=180, blank=True, default="")
    description = models.TextField()
    image = models.ImageField(
        upload_to=UploadTo("landing/courses"), blank=True, validators=[FileValidator("image")]
    )
    image_url = models.URLField(blank=True)
    icon = models.CharField(max_length=20, choices=ICONS, default="truck")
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
        ("contacted", "Bog'lanildi"),
        ("closed", "Yopildi"),
    ]
    name = models.CharField(max_length=120)
    phone = models.CharField(max_length=30)
    course = models.CharField(max_length=180)
    source = models.CharField(max_length=80, blank=True)
    status = models.CharField(max_length=10, choices=STATUS, default="new")
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ["-created_at"]


class NewsletterSubscriber(models.Model):
    email = models.EmailField(unique=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at"]
