from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.text import slugify

from core.validators import FileValidator, UploadTo


class Branch(models.Model):
    """O'quv markazi filiali (cheklanmagan miqdorda). Bitta Bosh filial (HQ) barchasini boshqaradi."""
    name = models.CharField("Filial nomi", max_length=140)
    slug = models.SlugField("Kod / Slug", max_length=80, unique=True, blank=True)
    city = models.CharField("Shahar / Tuman", max_length=100, default="Andijon")
    address = models.CharField("Manzil", max_length=255, blank=True)
    phone = models.CharField("Telefon", max_length=40, blank=True)
    working_hours = models.CharField(
        "Ish vaqti", max_length=120, blank=True, default="Dushanba–Shanba, 09:00–20:00"
    )
    latitude = models.FloatField(
        "Lokatsiya kengligi (Latitude)", null=True, blank=True,
        help_text="Masalan: 40.7821 — Telegram botda xarita lokatsiyasi yuborish uchun.",
    )
    longitude = models.FloatField(
        "Lokatsiya uzunligi (Longitude)", null=True, blank=True,
        help_text="Masalan: 72.3442 — Google/Yandex xarita havolasini pastga qo'ysangiz ham avtomatik aniqlanadi.",
    )
    map_url = models.URLField(
        "Xarita havolasi (Google / Yandex Maps)", blank=True,
        help_text="Xarita linkini joylasangiz, koordinatalar avtomatik to'ldiriladi.",
    )
    telegram_chat_id = models.CharField(
        "Filial Telegram Chat ID",
        max_length=64,
        blank=True,
        help_text="Shu filialga tushgan lidlar yuboriladigan Telegram chat/guruh ID (ixtiyoriy).",
    )
    is_headquarters = models.BooleanField(
        "Bosh filial (Katta filial)",
        default=False,
        help_text="Asosiy boshqaruv markazi.",
    )
    is_active = models.BooleanField("Faol", default=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-is_headquarters", "name"]
        verbose_name = "Filial"
        verbose_name_plural = "Filiallar"

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.name) or "filial"
            slug = base
            i = 2
            while Branch.objects.exclude(pk=self.pk).filter(slug=slug).exists():
                slug = f"{base}-{i}"
                i += 1
            self.slug = slug
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.name} (Bosh filial)" if self.is_headquarters else self.name


class Subject(models.Model):
    """O'qitiladigan fan / yo'nalish (Logistika, Matematika, Ingliz tili, Kimyo, Ona tili va h.k.)."""
    ICON_CHOICES = [
        ("logistics", "Logistika"),
        ("math", "Matematika"),
        ("english", "Ingliz tili"),
        ("language", "Ona tili va adabiyot"),
        ("chemistry", "Kimyo"),
        ("physics", "Fizika"),
        ("code", "Dasturlash / IT"),
        ("book", "Boshqa fan"),
    ]
    name = models.CharField("Fan nomi", max_length=120, unique=True)
    slug = models.SlugField("Slug", max_length=80, unique=True, blank=True)
    icon = models.CharField("Belgi", max_length=24, choices=ICON_CHOICES, default="book")
    color = models.CharField("Rang (HEX)", max_length=16, default="#2563eb")
    image = models.ImageField(
        "Fan rasmi (muqova)", upload_to=UploadTo("subjects"), blank=True, validators=[FileValidator("image")]
    )
    image_url = models.URLField("Rasm havolasi (ixtiyoriy)", blank=True)
    description = models.CharField("Qisqacha tavsif", max_length=255, blank=True)
    order = models.PositiveIntegerField("Tartib", default=1)
    is_active = models.BooleanField("Faol", default=True)

    @property
    def image_src(self):
        return self.image.url if self.image else self.image_url

    class Meta:
        ordering = ["order", "name"]
        verbose_name = "Fan / Yo'nalish"
        verbose_name_plural = "Fanlar / Yo'nalishlar"

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.name) or "fan"
            slug = base
            i = 2
            while Subject.objects.exclude(pk=self.pk).filter(slug=slug).exists():
                slug = f"{base}-{i}"
                i += 1
            self.slug = slug
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class Payment(models.Model):
    """O'quvchilar to'lovlari (Kirim) — filial va oy kesimida."""
    METHODS = [
        ("cash", "Naqd pul"),
        ("card", "Plastik karta / Terminal"),
        ("click", "Click"),
        ("payme", "Payme"),
        ("transfer", "Bank o'tkazmasi"),
    ]
    STATUS = [
        ("paid", "To'langan"),
        ("partial", "Qisman to'langan"),
        ("debt", "Qarzdorlik"),
    ]
    branch = models.ForeignKey(
        Branch, null=True, blank=True, on_delete=models.SET_NULL, related_name="payments", verbose_name="Filial"
    )
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="payments",
        limit_choices_to={"role": "student"},
        verbose_name="O'quvchi",
    )
    group = models.ForeignKey(
        "courses.Group", null=True, blank=True, on_delete=models.SET_NULL, related_name="payments", verbose_name="Guruh"
    )
    course = models.ForeignKey(
        "courses.Course", null=True, blank=True, on_delete=models.SET_NULL, related_name="payments", verbose_name="Kurs"
    )
    amount = models.BigIntegerField("To'lov summasi (so'm)", default=0)
    expected_amount = models.BigIntegerField("Kelishilgan summa (so'm)", default=0)
    discount = models.BigIntegerField("Chegirma (so'm)", default=0)
    method = models.CharField("To'lov turi", max_length=16, choices=METHODS, default="cash")
    status = models.CharField("Holati", max_length=12, choices=STATUS, default="paid", db_index=True)
    for_month = models.DateField("Qaysi oy uchun", default=timezone.localdate, db_index=True)
    paid_at = models.DateTimeField("To'lov sanasi", default=timezone.now, db_index=True)
    note = models.CharField("Izoh", max_length=255, blank=True)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        ordering = ["-paid_at", "-id"]
        verbose_name = "To'lov"
        verbose_name_plural = "To'lovlar"

    @property
    def debt_amount(self):
        expected = max(0, (self.expected_amount or self.amount) - (self.discount or 0))
        return max(0, expected - (self.amount or 0))

    def save(self, *args, **kwargs):
        if not self.branch_id:
            if self.group_id and self.group.branch_id:
                self.branch_id = self.group.branch_id
            elif self.student_id and self.student.branch_id:
                self.branch_id = self.student.branch_id
        if not self.expected_amount and self.amount:
            self.expected_amount = self.amount
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.student.display_name} — {self.amount:,} so'm"


class Expense(models.Model):
    """Filial va markaz xarajatlari (Chiqim) — Foyda/Zarar (P&L) hisobi uchun."""
    CATEGORIES = [
        ("rent", "Ijara"),
        ("salary", "Oylik maosh"),
        ("marketing", "Target / Reklama"),
        ("utilities", "Kommunal to'lovlar"),
        ("equipment", "Ofis / Jihozlar"),
        ("other", "Boshqa xarajat"),
    ]
    branch = models.ForeignKey(
        Branch, null=True, blank=True, on_delete=models.SET_NULL, related_name="expenses", verbose_name="Filial"
    )
    category = models.CharField("Kategoriya", max_length=20, choices=CATEGORIES, default="other", db_index=True)
    title = models.CharField("Xarajat nomi", max_length=180)
    amount = models.BigIntegerField("Summa (so'm)")
    expense_date = models.DateField("Sana", default=timezone.localdate, db_index=True)
    note = models.CharField("Izoh", max_length=255, blank=True)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-expense_date", "-id"]
        verbose_name = "Xarajat"
        verbose_name_plural = "Xarajatlar"

    def __str__(self):
        return f"{self.title} — {self.amount:,} so'm"


class Attendance(models.Model):
    """Guruh darslaridagi o'quvchi davomati."""
    STATUS = [
        ("present", "Keldi"),
        ("absent", "Kelmadi"),
        ("late", "Kechikdi"),
        ("excused", "Sababli"),
    ]
    group = models.ForeignKey("courses.Group", on_delete=models.CASCADE, related_name="attendances")
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="attendances")
    date = models.DateField("Sana", default=timezone.localdate, db_index=True)
    status = models.CharField("Holati", max_length=12, choices=STATUS, default="present")
    note = models.CharField("Izoh", max_length=200, blank=True)
    marked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        ordering = ["-date", "student__first_name"]
        constraints = [
            models.UniqueConstraint(fields=["group", "student", "date"], name="uniq_group_student_date_attendance")
        ]


class LeadNote(models.Model):
    """CRM lid bo'yicha qo'ng'iroq / muloqot izohlari."""
    lead = models.ForeignKey("landing.LandingLead", on_delete=models.CASCADE, related_name="lead_notes")
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    text = models.TextField("Izoh")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at"]


class LeadForm(models.Model):
    """Tahrirlanadigan lid forma: reklama, Instagram bio yoki QR kod uchun tayyor sahifa (/f/<slug>/)."""
    title = models.CharField("Forma nomi (ichki)", max_length=140, help_text="Faqat panelda ko'rinadi.")
    slug = models.SlugField("Havola nomi", max_length=60, unique=True, blank=True,
                            help_text="Havola: /f/havola-nomi/ — bo'sh qoldirsangiz avtomatik yaratiladi.")
    headline = models.CharField("Sarlavha", max_length=160)
    text = models.TextField("Qisqa ma'lumot", blank=True, help_text="Kurs haqida 1-3 jumla.")
    benefits = models.TextField("Afzalliklar", blank=True, help_text="Har birini yangi qatordan yozing.")
    price_text = models.CharField("Narx yoki aksiya", max_length=120, blank=True)
    image = models.ImageField("Rasm", upload_to=UploadTo("landing/forms"), blank=True,
                              validators=[FileValidator("image")])
    branch = models.ForeignKey(Branch, null=True, blank=True, on_delete=models.SET_NULL, related_name="lead_forms",
                               verbose_name="Filial", help_text="Bo'sh bo'lsa, mijoz filialni o'zi tanlaydi.")
    subject = models.ForeignKey(Subject, null=True, blank=True, on_delete=models.SET_NULL, related_name="lead_forms",
                                verbose_name="Fan / Yo'nalish")
    course = models.ForeignKey("landing.LandingCourse", null=True, blank=True, on_delete=models.SET_NULL,
                               related_name="lead_forms", verbose_name="Kurs",
                               help_text="Bo'sh bo'lsa, mijoz kursni ro'yxatdan tanlaydi.")
    question = models.CharField("Qo'shimcha savol", max_length=160, blank=True,
                                help_text="Masalan: Qaysi vaqtda o'qish qulay?")
    question_options = models.TextField("Javob variantlari", blank=True,
                                        help_text="Har birini yangi qatordan. Bo'sh bo'lsa, erkin matn yoziladi.")
    button_label = models.CharField("Tugma matni", max_length=60, default="Ariza yuborish")
    success_text = models.TextField("Yuborilgandan keyingi matn", blank=True,
                                    default="Arizangiz qabul qilindi. Menejerimiz tez orada bog'lanadi.")
    bot_text = models.TextField("Telegram bot yuboradigan ma'lumot", blank=True,
                                help_text="Mijoz botga o'tganda kurs ma'lumotidan keyin shu matn ham yuboriladi.")
    is_active = models.BooleanField("Faol", default=True)
    views = models.PositiveIntegerField("Ko'rishlar", default=0, editable=False)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-is_active", "-created_at"]
        verbose_name = "Lid forma"
        verbose_name_plural = "Lid formalar"

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.title)[:50] or "forma"
            slug, i = base, 2
            while LeadForm.objects.exclude(pk=self.pk).filter(slug=slug).exists():
                slug, i = f"{base}-{i}", i + 1
            self.slug = slug
        super().save(*args, **kwargs)

    def __str__(self):
        return self.title

    @property
    def benefits_list(self):
        return [x.strip() for x in self.benefits.splitlines() if x.strip()]

    @property
    def options_list(self):
        return [x.strip() for x in self.question_options.splitlines() if x.strip()]


class IntegrationLog(models.Model):
    """Tashqi tizimlardan (Meta, Yuboraman, boshqalar) kelgan so'rovlar jurnali."""
    channel = models.CharField(max_length=30, db_index=True)
    ok = models.BooleanField(default=False)
    detail = models.CharField(max_length=300, blank=True)
    lead = models.ForeignKey("landing.LandingLead", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ["-created_at", "-id"]


class BotUser(models.Model):
    """Telegram botga kirgan foydalanuvchilar (tili va oxirgi faolligi bilan)."""
    chat_id = models.BigIntegerField(unique=True)
    name = models.CharField(max_length=150, blank=True)
    username = models.CharField(max_length=80, blank=True)
    language = models.CharField(max_length=5, default="uz")
    created_at = models.DateTimeField(default=timezone.now)
    last_seen = models.DateTimeField(default=timezone.now)
    state = models.JSONField(default=dict, blank=True)  # chala ariza: bot qayta ishga tushsa ham davom etadi
    state_at = models.DateTimeField(null=True, blank=True)
    is_muted = models.BooleanField(default=False)
    is_blocked = models.BooleanField(default=False)

    class Meta:
        ordering = ["-last_seen"]


class Broadcast(models.Model):
    """Bot orqali ommaviy xabar. Avval qoralama ko'rib chiqiladi, tasdiqlangach navbatga qo'yiladi."""
    DRAFT, QUEUED, CANCELLED = "draft", "queued", "cancelled"
    STATUS_CHOICES = [(DRAFT, "Qoralama"), (QUEUED, "Yuborilgan"), (CANCELLED, "To'xtatilgan")]
    AUDIENCE_CHOICES = [
        ("students", "O'quvchilar (botga bog'langan)"), ("debtors", "Shu oy qarzi bor o'quvchilar"),
        ("leads", "Ariza qoldirgan, hali o'quvchi bo'lmaganlar"), ("all", "Botdan foydalangan hamma")]

    text = models.TextField("Xabar matni", max_length=3500)
    audience = models.CharField("Kimga", max_length=16, choices=AUDIENCE_CHOICES, default="students")
    branch = models.ForeignKey(Branch, null=True, blank=True, on_delete=models.SET_NULL, related_name="+", verbose_name="Filial")
    group = models.ForeignKey("courses.Group", null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
                              verbose_name="Guruh")
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default=DRAFT, db_index=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(default=timezone.now)
    queued_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]


class BotMessage(models.Model):
    """Botdan chiqadigan xabarlar navbati. Kalit (dedupe_key) bitta eslatma ikki marta ketmasligini ta'minlaydi."""
    QUEUED, SENDING, SENT, FAILED, BLOCKED, SKIPPED = "queued", "sending", "sent", "failed", "blocked", "skipped"
    STATUS_CHOICES = [(QUEUED, "Navbatda"), (SENDING, "Yuborilmoqda"), (SENT, "Yetkazildi"), (FAILED, "Xato"),
                      (BLOCKED, "Botni bloklagan"), (SKIPPED, "Bekor qilindi")]
    KIND_CHOICES = [("payment", "To'lov eslatmasi"), ("lesson", "Dars eslatmasi"), ("broadcast", "Ommaviy xabar")]

    chat_id = models.BigIntegerField()
    kind = models.CharField(max_length=12, choices=KIND_CHOICES)
    broadcast = models.ForeignKey(Broadcast, null=True, blank=True, on_delete=models.CASCADE, related_name="messages")
    text = models.TextField()
    dedupe_key = models.CharField(max_length=120, unique=True)
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default=QUEUED)
    attempts = models.PositiveSmallIntegerField(default=0)
    error = models.CharField(max_length=200, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["id"]
        indexes = [models.Index(fields=["status", "id"])]
