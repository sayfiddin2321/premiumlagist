from django.conf import settings
from django.db import models
from django.db.models import Q, Sum
from django.utils import timezone

from core.validators import FileValidator, UploadTo
from courses.models import Course
from lessons.models import Textbook


class Test(models.Model):
    STATUS = [("draft", "Qoralama"), ("open", "Ochiq"), ("closed", "Yopiq")]
    title = models.CharField("Test nomi", max_length=180)
    description = models.TextField("Tavsif", blank=True)
    course = models.ForeignKey(Course, on_delete=models.PROTECT, related_name="tests", verbose_name="Kurs")
    textbook = models.ForeignKey(Textbook, null=True, blank=True, on_delete=models.SET_NULL, related_name="tests",
                                 verbose_name="Darslik / mavzu")
    time_limit_minutes = models.PositiveIntegerField("Test vaqti (daqiqa, ixtiyoriy)", null=True, blank=True)
    pass_percent = models.PositiveSmallIntegerField("O'tish foizi", default=60)
    max_attempts = models.PositiveSmallIntegerField("Urinishlar soni", default=1)
    status = models.CharField("Holati", max_length=10, choices=STATUS, default="draft")
    deadline = models.DateTimeField("Muddat (ixtiyoriy)", null=True, blank=True)
    shuffle_questions = models.BooleanField("Savollarni aralashtirish", default=False)
    shuffle_options = models.BooleanField("Variantlarni aralashtirish", default=False)
    is_final_exam = models.BooleanField(
        "Yakuniy test (yopiq Telegram guruhga kirish)", default=False,
        help_text="Yoqilsa, testdan o'tgan o'quvchiga faqat o'zi foydalana oladigan yopiq Telegram guruh linki ochiladi."
    )
    telegram_group_id = models.CharField(
        "Yopiq Telegram kanal/guruh ID", max_length=64, blank=True,
        help_text="Masalan: -1001234567890 (bot ushbu kanal/guruhda admin bo'lishi shart)."
    )
    telegram_group_title = models.CharField("Yopiq guruh nomi", max_length=160, blank=True)
    telegram_max_uses = models.PositiveSmallIntegerField(
        "Linkdan foydalanish limiti (har bir o'quvchi uchun)", default=2
    )
    telegram_link_ttl_minutes = models.PositiveIntegerField(
        "Har bir link amal qilish muddati (daqiqa)", default=60
    )
    is_archived = models.BooleanField(default=False)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.title

    @property
    def max_score(self):
        return self.questions.filter(is_archived=False).aggregate(s=Sum("points"))["s"] or 0

    @property
    def is_deadline_passed(self):
        return bool(self.deadline and self.deadline < timezone.now())


class Question(models.Model):
    KINDS = [("single", "Bitta to'g'ri javobli"), ("image", "Rasmli savol"), ("text", "Matnli javob")]
    test = models.ForeignKey(Test, on_delete=models.CASCADE, related_name="questions")
    kind = models.CharField("Savol turi", max_length=10, choices=KINDS, default="single")
    text = models.TextField("Savol matni")
    image = models.ImageField("Rasm", upload_to=UploadTo("question_images"), blank=True,
                              validators=[FileValidator("image")])
    points = models.PositiveSmallIntegerField("Ball", default=1)
    order = models.PositiveIntegerField(default=1)
    is_archived = models.BooleanField(default=False)

    class Meta:
        ordering = ["order", "id"]

    @property
    def is_auto(self):
        return self.kind in ("single", "image")


class AnswerOption(models.Model):
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name="options")
    label = models.CharField(max_length=1, default="A")
    text = models.CharField(max_length=500)
    is_correct = models.BooleanField(default=False)

    class Meta:
        ordering = ["label"]


class TestPermission(models.Model):
    test = models.ForeignKey(Test, on_delete=models.CASCADE, related_name="permissions")
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="test_permissions")
    extra_attempts = models.PositiveSmallIntegerField("Qo'shimcha urinishlar", default=0)
    extra_invite_uses = models.PositiveSmallIntegerField("Qo'shimcha Telegram link urinishlari", default=0)
    granted_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")
    granted_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["test", "student"], name="uniq_test_permission")]


class TestAttempt(models.Model):
    IN_PROGRESS, PENDING, GRADED = "in_progress", "pending", "graded"
    STATUS = [(IN_PROGRESS, "Jarayonda"), (PENDING, "Tekshiruv kutilmoqda"), (GRADED, "Yakunlangan")]
    test = models.ForeignKey(Test, on_delete=models.PROTECT, related_name="attempts")
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="attempts")
    attempt_no = models.PositiveSmallIntegerField(default=1)
    status = models.CharField(max_length=12, choices=STATUS, default=IN_PROGRESS, db_index=True)
    started_at = models.DateTimeField(default=timezone.now)
    finished_at = models.DateTimeField(null=True, blank=True, db_index=True)
    score = models.FloatField(default=0)
    max_score = models.FloatField(default=0)
    test_snapshot = models.JSONField(default=dict, blank=True)
    correct_count = models.PositiveIntegerField(default=0)
    wrong_count = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["-started_at"]
        constraints = [
            models.UniqueConstraint(fields=["test", "student", "attempt_no"], name="uniq_attempt_no"),
            models.UniqueConstraint(fields=["test", "student"], condition=Q(status="in_progress"),
                                    name="uniq_open_attempt"),
        ]

    @property
    def percent(self):
        return round(self.score / self.max_score * 100, 1) if self.max_score else 0

    @property
    def passed(self):
        pass_percent = self.test_snapshot.get("pass_percent", self.test.pass_percent)
        return self.status == self.GRADED and self.percent >= pass_percent


class StudentAnswer(models.Model):
    attempt = models.ForeignKey(TestAttempt, on_delete=models.CASCADE, related_name="answers")
    question = models.ForeignKey(Question, on_delete=models.PROTECT, related_name="answers")
    selected_option = models.ForeignKey(AnswerOption, null=True, blank=True, on_delete=models.SET_NULL,
                                        related_name="+")
    text_answer = models.TextField(blank=True)
    is_correct = models.BooleanField(null=True)
    points_awarded = models.FloatField(default=0)
    review_status = models.CharField(max_length=10, default="auto")  # auto | pending | reviewed
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="+")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    teacher_comment = models.CharField(max_length=500, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["attempt", "question"], name="uniq_attempt_question")]


class FinalExamInvite(models.Model):
    """Yakuniy testdan o'tgan o'quvchi uchun shaxsiy, tarqatishdan himoyalangan Telegram link."""
    ACTIVE, APPROVED, REVOKED, EXPIRED = "active", "approved", "revoked", "expired"
    STATUS = [
        (ACTIVE, "Faol (kutilmoqda)"),
        (APPROVED, "Tasdiqlangan (kirdi)"),
        (REVOKED, "Bekor qilingan"),
        (EXPIRED, "Muddati tugagan"),
    ]
    test = models.ForeignKey(Test, on_delete=models.CASCADE, related_name="telegram_invites")
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="telegram_invites")
    attempt = models.ForeignKey(TestAttempt, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    invite_link = models.URLField("Telegram havola", max_length=255, unique=True)
    attempt_number = models.PositiveSmallIntegerField("Urinish raqami", default=1)
    status = models.CharField("Holati", max_length=12, choices=STATUS, default=ACTIVE, db_index=True)
    claimed_by_telegram_id = models.BigIntegerField("Kirgan Telegram ID", null=True, blank=True)
    blocked_attempts = models.PositiveIntegerField("Bloklangan begona urinishlar", default=0)
    expires_at = models.DateTimeField("Amal qilish muddati")
    used_at = models.DateTimeField("Kirgan vaqti", null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at"]

    @property
    def is_expired(self):
        return timezone.now() > self.expires_at
