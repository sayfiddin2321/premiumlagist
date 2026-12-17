from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone


class User(AbstractUser):
    ROLE_ADMIN, ROLE_TEACHER, ROLE_STUDENT = "admin", "teacher", "student"
    ROLE_CHOICES = [(ROLE_ADMIN, "Super Admin"), (ROLE_TEACHER, "O'qituvchi"), (ROLE_STUDENT, "Student")]
    LANG_CHOICES = [("uz", "O'zbekcha"), ("ru", "Русский"), ("en", "English")]

    role = models.CharField("Rol", max_length=10, choices=ROLE_CHOICES, default=ROLE_STUDENT, db_index=True)
    phone = models.CharField("Telefon", max_length=20, blank=True)
    language = models.CharField("Til", max_length=5, choices=LANG_CHOICES, default="uz")
    created_by = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    def save(self, *args, **kwargs):
        if self._state.adding and self.is_superuser and self.role == self.ROLE_STUDENT:
            self.role = self.ROLE_ADMIN
        super().save(*args, **kwargs)

    @property
    def is_admin_role(self):
        return self.role == self.ROLE_ADMIN

    @property
    def is_teacher_role(self):
        return self.role == self.ROLE_TEACHER

    @property
    def is_student_role(self):
        return self.role == self.ROLE_STUDENT

    @property
    def is_staff_role(self):
        return self.role in (self.ROLE_ADMIN, self.ROLE_TEACHER)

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
    platform_name = models.CharField("Platforma nomi", max_length=80, default="Logistika LMS")
    default_pass_percent = models.PositiveSmallIntegerField("Testdan o'tish foizi (standart)", default=60)
    default_max_attempts = models.PositiveSmallIntegerField("Urinishlar soni (standart)", default=1)
    teachers_own_groups_only = models.BooleanField(
        "O'qituvchi faqat o'z guruhlari va o'zi yaratgan studentlarni ko'radi", default=False,
        help_text="O'chiq bo'lsa, o'qituvchi barcha studentlarni ko'radi (ТZ bo'yicha standart).")
    telegram_bot_token = models.CharField(
        "Telegram Bot Token", max_length=120, blank=True,
        help_text="BotFather bergan token (masalan: 123456:ABC-DEF...). Bo'sh bo'lsa Telegram xabarnoma o'chiq.")
    telegram_chat_id = models.CharField(
        "Super Admin Telegram Chat ID", max_length=64, blank=True,
        help_text="Arizalar boradigan Telegram chat yoki guruh ID raqami (masalan: 123456789 yoki -100...).")

    @classmethod
    def get(cls):
        obj, _ = cls.objects.get_or_create(singleton=1)
        return obj


# --- avtomatik profillar ---
from django.db.models.signals import post_save  # noqa: E402
from django.dispatch import receiver  # noqa: E402


@receiver(post_save, sender=User)
def _ensure_profile(sender, instance, created, **kwargs):
    if instance.role == User.ROLE_STUDENT:
        StudentProfile.objects.get_or_create(user=instance)
    elif instance.role == User.ROLE_TEACHER:
        TeacherProfile.objects.get_or_create(user=instance)
