from django import forms

from core.forms import StyledMixin
from core.sanitize import clean_html
from core.validators import FileValidator
from courses.models import Course
from .models import Lesson, LessonMaterial, Textbook

DOC_ACCEPT = ".pdf,.doc,.docx,application/pdf,application/msword,application/vnd.openxmlformats-officedocument.wordprocessingml.document"


class TextbookForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = Textbook
        fields = ["title", "description", "cover", "course", "status"]
        widgets = {"description": forms.Textarea(attrs={"rows": 3}), "cover": forms.FileInput}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["course"].queryset = Course.objects.filter(is_archived=False)


class LessonForm(StyledMixin, forms.ModelForm):
    document_file = forms.FileField(
        label="PDF / Word fayl (PDF, DOC, DOCX — 25 MB gacha)",
        required=False,
        validators=[FileValidator("document")],
        widget=forms.FileInput(attrs={"accept": DOC_ACCEPT}),
    )
    document_title = forms.CharField(
        label="Fayl nomi (ixtiyoriy)",
        max_length=180,
        required=False,
    )

    class Meta:
        model = Lesson
        fields = ["title", "description", "kind", "order", "content", "video_file", "duration_seconds"]
        widgets = {"description": forms.Textarea(attrs={"rows": 2}), "content": forms.HiddenInput,
                   "video_file": forms.FileInput(attrs={"accept": "video/mp4,video/webm,video/ogg,video/quicktime,.mp4,.webm,.ogg,.mov,.m4v"}),
                   "duration_seconds": forms.HiddenInput}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["duration_seconds"].required = False

    def clean_duration_seconds(self):
        return self.cleaned_data.get("duration_seconds") or 0

    def clean_content(self):
        return clean_html(self.cleaned_data.get("content", ""))

    def clean(self):
        data = super().clean()
        kind = data.get("kind")
        if kind == "video" and not (data.get("video_file") or (self.instance.pk and self.instance.video_file)):
            self.add_error("video_file", "Video dars uchun video faylni yuklang.")
        if kind == "text":
            import re
            plain = re.sub(r"<(?!img)[^>]+>", "", data.get("content", "") or "").replace("&nbsp;", " ").strip()
            if not plain and "<img" not in (data.get("content") or ""):
                self.add_error("content", "Yozma dars matnini kiriting.")
        return data


class MaterialForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = LessonMaterial
        fields = ["title", "file"]
        widgets = {"file": forms.FileInput(attrs={"accept": DOC_ACCEPT})}
