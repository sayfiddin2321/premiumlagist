import secrets

from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone


class User(AbstractUser):
    ROLE_ADMIN, ROLE_BRANCH_ADMIN, ROLE_TEACHER, ROLE_STUDENT = "admin", "branch_admin", "teacher", "student"
    ROLE_CHOICES = [
        (ROLE_ADMIN, "Super Admin (Bosh filial)"),
        (ROLE_BRANCH_ADMIN, "Filial admini"),
        (ROLE_TEACHER, "O'qituvchi"),
        (ROLE_STUDENT, "O'quvchi"),
    ]
    LANG_CHOICES = [("uz", "O'zbekcha"), ("ru", "Русский"), ("en", "English")]

    role = models.CharField("Rol", max_length=16, choices=ROLE_CHOICES, default=ROLE_STUDENT, db_index=True)
    branch = models.ForeignKey(
        "crm.Branch", null=True, blank=True, on_delete=models.SET_NULL, related_name="users", verbose_name="Filial"
    )
    phone = models.CharField("Telefon", max_length=20, blank=True)
    language = models.CharField("Til", max_length=5, choices=LANG_CHOICES, default="uz")
    telegram_id = models.BigIntegerField("Telegram ID", null=True, blank=True, unique=True, db_index=True)
    telegram_username = models.CharField("Telegram username", max_length=80, blank=True)
    telegram_bind_token = models.CharField(max_length=64, blank=True, db_index=True)
    deactivated_at = models.DateTimeField(null=True, blank=True, editable=False)
    created_by = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    def ensure_telegram_bind_token(self) -> str:
        if not self.telegram_bind_token:
            self.telegram_bind_token = secrets.token_urlsafe(18)
            self.save(update_fields=["telegram_bind_token"])
        return self.telegram_bind_token

    def save(self, *args, **kwargs):
        if self._state.adding and self.is_superuser and self.role == self.ROLE_STUDENT:
            self.role = self.ROLE_ADMIN
        fields = kwargs.get("update_fields")
        if fields is None or "is_active" in fields:  # nofaol qilingan sana qarz hisobi uchun kerak
            self.deactivated_at = None if self.is_active else (self.deactivated_at or timezone.now())
            if fields is not None:
                kwargs["update_fields"] = {*fields, "deactivated_at"}
        super().save(*args, **kwargs)

    @property
    def is_admin_role(self):
        return self.role == self.ROLE_ADMIN

    @property
    def is_branch_admin_role(self):
        return self.role == self.ROLE_BRANCH_ADMIN

    @property
    def is_manager_role(self):
        return self.role in (self.ROLE_ADMIN, self.ROLE_BRANCH_ADMIN)

    @property
    def is_teacher_role(self):
        return self.role == self.ROLE_TEACHER

    @property
    def is_student_role(self):
        return self.role == self.ROLE_STUDENT

    @property
    def is_staff_role(self):
        return self.role in (self.ROLE_ADMIN, self.ROLE_BRANCH_ADMIN, self.ROLE_TEACHER)

    @property
    def display_name(self):
        return self.get_full_name().strip() or self.username


class StudentProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="student_profile")
    last_activity = models.DateTimeField("Oxirgi faollik", null=True, blank=True)
    note = models.CharField("Izoh", max_length=255, blank=True)


class TeacherProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="teacher_profile")
    bio = models.CharField("Qisqacha ma'lumot", max_length=255, blank=True)


class Notification(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="notifications")
    title = models.CharField(max_length=160)
    message = models.CharField(max_length=500, blank=True)
    link = models.CharField(max_length=300, blank=True)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)
    dedupe_key = models.CharField(max_length=120, blank=True, db_index=True)

    class Meta:
        ordering = ["-created_at", "-id"]


class ActivityLog(models.Model):
    actor = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="activity_logs")
    actor_name = models.CharField(max_length=150, blank=True)
    action = models.CharField(max_length=80, db_index=True)
    detail = models.CharField(max_length=500, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ["-created_at", "-id"]


class PlatformSetting(models.Model):
    singleton = models.PositiveSmallIntegerField(default=1, unique=True, editable=False)
    platform_name = models.CharField("Platforma nomi", max_length=80, default="Premium Logist")
    default_pass_percent = models.PositiveSmallIntegerField("Testdan o'tish foizi (standart)", default=60)
    default_max_attempts = models.PositiveSmallIntegerField("Urinishlar soni (standart)", default=1)
    teachers_own_groups_only = models.BooleanField(
        "O'qituvchi faqat o'z guruhlari va o'zi yaratgan o'quvchilarni ko'radi", default=False,
        help_text="O'chiq bo'lsa, o'qituvchi barcha o'quvchilarni ko'radi.")
    telegram_bot_token = models.CharField(
        "Telegram Bot Token", max_length=120, blank=True,
        help_text="BotFather bergan token (masalan: 123456:ABC-DEF...). Bo'sh bo'lsa Telegram xabarnoma o'chiq.")
    telegram_bot_username = models.CharField(
        "Telegram Bot Username (@ siz)", max_length=80, blank=True,
        help_text="Masalan: PremiumLogistBot — saytdan botga va yopiq guruhga ulash uchun.")
    telegram_chat_id = models.CharField(
        "Super Admin Telegram Chat ID", max_length=64, blank=True,
        help_text="Arizalar boradigan Telegram chat yoki guruh ID raqami (masalan: 123456789 yoki -100...).")
    yuboraman_webhook_secret = models.CharField(
        "Yuboraman.uz Webhook maxfiy kaliti", max_length=96, blank=True,
        help_text="Yuboraman.uz dan keladigan Instagram/Facebook lidlarni tekshirish kaliti.")
    meta_pixel_id = models.CharField(
        "Meta (Instagram) Pixel ID", max_length=40, blank=True,
        help_text="Instagram target reklama konversiyasini kuzatish uchun Pixel ID.")
    meta_verify_token = models.CharField(
        "Meta Webhook tekshiruv kaliti (Verify Token)", max_length=96, blank=True,
        help_text="Meta for Developers sahifasida Webhook qo'shayotganda shu kalit kiritiladi.")
    meta_app_secret = models.CharField(
        "Meta App Secret", max_length=120, blank=True,
        help_text="Kelgan so'rov haqiqatan Meta'dan ekanini tekshirish uchun.")
    meta_page_token = models.TextField(
        "Meta Page Access Token", blank=True,
        help_text="Instagram ulangan Facebook sahifa tokeni (leads_retrieval ruxsati bilan).")
    site_url = models.URLField(
        "Sayt manzili", blank=True,
        help_text="Masalan: https://premiumlogist.uz — bot va reklama havolalarida ishlatiladi.")
    allow_public_registration = models.BooleanField(
        "Saytda ochiq ro'yxatdan o'tishga ruxsat", default=True,
        help_text="Yoqilsa, yangi o'quvchilar saytdan o'zi ro'yxatdan o'ta oladi.")
    bot_welcome_text = models.TextField(
        "Telegram Bot: Salomlashish matni (/start)", blank=True,
        help_text="Bo'sh qoldirilsa standart matn ishlatiladi. HTML teglar (<b>, <i>) ishlaydi.")
    bot_after_enroll_text = models.TextField(
        "Telegram Bot: Ariza qabul qilingandan keyingi matn", blank=True,
        help_text="Mijoz bot orqali ariza qoldirgach yuboriladigan qo'shimcha matn (masalan, chegirma yoki manzil).")

    bot_info_text = models.TextField(
        "Telegram Bot: «Aloqa» bo'limiga qo'shimcha matn", blank=True,
        help_text="Ish vaqti, mo'ljal yoki aksiya haqida ma'lumot.")
    payment_reminder_on = models.BooleanField("To'lov eslatmasi yuborilsin", default=False)
    payment_reminder_days = models.CharField(
        "Oyning qaysi kunlari", max_length=40, default="5, 15, 25",
        help_text="Vergul bilan: 5, 15, 25. Faqat shu oy qarzi bor va botga bog'langan o'quvchilarga boradi.")
    reminder_hour = models.PositiveSmallIntegerField(
        "Soat nechada", default=10, help_text="To'lov eslatmasi shu soatdan boshlab yuboriladi (8 dan 20 gacha).")
    lesson_reminder_on = models.BooleanField("Dars eslatmasi yuborilsin", default=False)
    lesson_reminder_minutes = models.PositiveSmallIntegerField(
        "Darsdan necha daqiqa oldin", default=60, help_text="Guruhdagi «Dars jadvali» matnidan olinadi, masalan: Du-Chor-Ju 14:00.")
    bot_last_seen = models.DateTimeField("Bot oxirgi marta ishlagan vaqt", null=True, blank=True, editable=False)

    @classmethod
    def get(cls):
        obj, _ = cls.objects.get_or_create(singleton=1)
        missing = [f for f in ("yuboraman_webhook_secret", "meta_verify_token") if not getattr(obj, f)]
        if missing:
            for f in missing:
                setattr(obj, f, secrets.token_hex(16))
            obj.save(update_fields=missing)
        return obj

    @property
    def bot_online(self):
        from datetime import timedelta
        return bool(self.bot_last_seen and timezone.now() - self.bot_last_seen < timedelta(minutes=2))


# --- avtomatik profillar ---
from django.db.models.signals import post_save  # noqa: E402
from django.dispatch import receiver  # noqa: E402


@receiver(post_save, sender=User)
def _ensure_profile(sender, instance, created, **kwargs):
    if instance.role == User.ROLE_STUDENT:
        StudentProfile.objects.get_or_create(user=instance)
    elif instance.role == User.ROLE_TEACHER:
        TeacherProfile.objects.get_or_create(user=instance)
