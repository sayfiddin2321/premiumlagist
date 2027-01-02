from django.conf import settings
from django.db import models
from django.utils import timezone


from core.validators import FileValidator, UploadTo


class Course(models.Model):
    title = models.CharField("Kurs nomi", max_length=160)
    subject = models.ForeignKey(
        "crm.Subject", null=True, blank=True, on_delete=models.SET_NULL, related_name="courses", verbose_name="Fan / Yo'nalish"
    )
    branch = models.ForeignKey(
        "crm.Branch", null=True, blank=True, on_delete=models.SET_NULL, related_name="courses",
        verbose_name="Filial (bo'sh = barcha filiallar)"
    )
    description = models.TextField("Tavsif", blank=True)
    price = models.BigIntegerField("Oylik narx (so'm)", default=0)
    duration_text = models.CharField("Davomiyligi", max_length=60, blank=True)
    cover = models.ImageField("Muqova rasmi", upload_to=UploadTo("course_covers"), blank=True,
                              validators=[FileValidator("image")])
    is_archived = models.BooleanField("Arxivda", default=False)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["title"]

    def __str__(self):
        return self.title


class Group(models.Model):
    name = models.CharField("Guruh nomi", max_length=120)
    branch = models.ForeignKey(
        "crm.Branch", null=True, blank=True, on_delete=models.SET_NULL, related_name="groups", verbose_name="Filial"
    )
    schedule_text = models.CharField("Dars jadvali", max_length=120, blank=True, help_text="Masalan: Du-Chor-Ju 14:00")
    monthly_fee = models.BigIntegerField("Oylik to'lov (so'm)", default=0)
    description = models.CharField("Izoh", max_length=255, blank=True)
    courses = models.ManyToManyField(Course, blank=True, related_name="groups", verbose_name="Kurslar")
    students = models.ManyToManyField(settings.AUTH_USER_MODEL, through="GroupStudent", related_name="lms_groups")
    teachers = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name="teaching_groups",
                                      limit_choices_to={"role": "teacher"}, verbose_name="Mas'ul o'qituvchilar")
    is_archived = models.BooleanField(default=False)
    archived_at = models.DateTimeField(null=True, blank=True, editable=False)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class GroupStudent(models.Model):
    group = models.ForeignKey(Group, on_delete=models.CASCADE, related_name="memberships")
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="group_memberships")
    joined_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["group", "student"], name="uniq_group_student")]


class PastMembership(models.Model):
    """Guruhdan chiqqan o'quvchi: o'qigan oylari uchun qarzi hisobdan yo'qolmasligi uchun saqlanadi."""
    group = models.ForeignKey(Group, on_delete=models.CASCADE, related_name="past_memberships")
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="past_memberships")
    joined_at = models.DateTimeField()
    left_at = models.DateTimeField(default=timezone.now, db_index=True)
    monthly_fee = models.BigIntegerField(default=0)

    class Meta:
        ordering = ["-left_at"]


class StudentCourse(models.Model):
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="course_links")
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="student_links")
    assigned_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="+")
    assigned_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["student", "course"], name="uniq_student_course")]
