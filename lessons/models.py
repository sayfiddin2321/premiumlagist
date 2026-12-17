from django.conf import settings
from django.db import models
from django.utils import timezone

from core.validators import FileValidator, UploadTo
from courses.models import Course


class Textbook(models.Model):
    STATUS = [("draft", "Qoralama"), ("published", "E'lon qilingan")]
    title = models.CharField("Darslik nomi", max_length=180)
    description = models.TextField("Tavsif", blank=True)
    cover = models.ImageField("Muqova rasmi", upload_to=UploadTo("covers"), blank=True,
                              validators=[FileValidator("image")])
    course = models.ForeignKey(Course, on_delete=models.PROTECT, related_name="textbooks", verbose_name="Kurs")
    status = models.CharField("Holati", max_length=10, choices=STATUS, default="published")
    is_archived = models.BooleanField(default=False)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")
    created_at = models.DateTimeField("Yaratilgan sana", default=timezone.now)

    class Meta:
        ordering = ["course__title", "title"]

    def __str__(self):
        return self.title


class Lesson(models.Model):
    KINDS = [("video", "Video dars"), ("text", "Yozma dars"), ("file", "PDF / Word")]
    textbook = models.ForeignKey(Textbook, on_delete=models.PROTECT, related_name="lessons")
    title = models.CharField("Dars nomi", max_length=180)
    description = models.TextField("Tavsif", blank=True)
    kind = models.CharField("Dars turi", max_length=10, choices=KINDS, default="text")
    order = models.PositiveIntegerField("Tartib raqami", default=1)
    content = models.TextField("Matn", blank=True)
    video_file = models.FileField("Video fayl", upload_to=UploadTo("videos"), blank=True,
                                  validators=[FileValidator("video")])
    duration_seconds = models.PositiveIntegerField("Davomiyligi (soniya)", default=0)
    is_archived = models.BooleanField(default=False)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["textbook_id", "order", "id"]

    def __str__(self):
        return self.title


class LessonMaterial(models.Model):
    lesson = models.ForeignKey(Lesson, on_delete=models.CASCADE, related_name="materials")
    title = models.CharField("Fayl nomi", max_length=180, blank=True)
    file = models.FileField("Fayl (PDF, DOC, DOCX)", upload_to=UploadTo("materials"),
                            validators=[FileValidator("document")])
    uploaded_at = models.DateTimeField(default=timezone.now)

    @property
    def ext(self):
        return self.file.name.rsplit(".", 1)[-1].lower()


class LessonProgress(models.Model):
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="lesson_progress")
    lesson = models.ForeignKey(Lesson, on_delete=models.PROTECT, related_name="progress")
    started_at = models.DateTimeField("Ochgan vaqt", default=timezone.now)     # darsni ochdi
    viewed_at = models.DateTimeField("Ko'rgan vaqt", null=True, blank=True)    # darsni haqiqatan ko'rdi
    last_opened_at = models.DateTimeField(default=timezone.now)
    last_position = models.PositiveIntegerField(default=0)                      # video, soniya
    completed = models.BooleanField("Yakunlangan", default=False, db_index=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["student", "lesson"], name="uniq_progress")]
