from django import forms

from core.forms import StyledMixin
from courses.models import Course
from lessons.models import Textbook
from .models import Question, Test

LABELS = ["A", "B", "C", "D"]


class TestForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = Test
        fields = [
            "title", "description", "course", "textbook", "time_limit_minutes", "pass_percent",
            "max_attempts", "status", "deadline", "shuffle_questions", "shuffle_options",
            "is_final_exam", "telegram_group_title", "telegram_group_id",
            "telegram_max_uses", "telegram_link_ttl_minutes",
        ]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3}),
            "deadline": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["course"].queryset = Course.objects.filter(is_archived=False)
        self.fields["textbook"].queryset = Textbook.objects.filter(is_archived=False)
        self.fields["textbook"].required = False
        self.fields["telegram_max_uses"].required = False
        self.fields["telegram_link_ttl_minutes"].required = False
        self.fields["deadline"].input_formats = ["%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M"]

    def clean_telegram_max_uses(self):
        return self.cleaned_data.get("telegram_max_uses") or 2

    def clean_telegram_link_ttl_minutes(self):
        return self.cleaned_data.get("telegram_link_ttl_minutes") or 60

    def clean_pass_percent(self):
        v = self.cleaned_data["pass_percent"]
        if not 1 <= v <= 100:
            raise forms.ValidationError("1 dan 100 gacha bo'lishi kerak.")
        return v

    def clean_max_attempts(self):
        v = self.cleaned_data["max_attempts"]
        if v < 1:
            raise forms.ValidationError("Kamida 1 ta urinish bo'lishi kerak.")
        return v

    def clean(self):
        d = super().clean()
        if d.get("textbook") and d.get("course") and d["textbook"].course_id != d["course"].pk:
            self.add_error("textbook", "Tanlangan darslik bu kursga tegishli emas.")
        return d


class QuestionForm(StyledMixin, forms.ModelForm):
    option_a = forms.CharField(label="A variant", required=False, max_length=500)
    option_b = forms.CharField(label="B variant", required=False, max_length=500)
    option_c = forms.CharField(label="C variant", required=False, max_length=500)
    option_d = forms.CharField(label="D variant", required=False, max_length=500)
    correct = forms.ChoiceField(label="To'g'ri javob", required=False, choices=[("", "—")] + [(l, l) for l in LABELS])

    class Meta:
        model = Question
        fields = ["kind", "text", "image", "points"]
        widgets = {"text": forms.Textarea(attrs={"rows": 3}), "image": forms.FileInput}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            for o in self.instance.options.all():
                self.fields[f"option_{o.label.lower()}"].initial = o.text
                if o.is_correct:
                    self.fields["correct"].initial = o.label

    def clean_points(self):
        v = self.cleaned_data["points"]
        if v < 1:
            raise forms.ValidationError("Ball kamida 1 bo'lishi kerak.")
        return v

    def clean(self):
        d = super().clean()
        kind = d.get("kind")
        if kind in ("single", "image"):
            for l in LABELS:
                if not (d.get(f"option_{l.lower()}") or "").strip():
                    self.add_error(f"option_{l.lower()}", "Variantni kiriting.")
            if not d.get("correct"):
                self.add_error("correct", "To'g'ri javobni belgilang.")
        if kind == "image" and not (d.get("image") or (self.instance.pk and self.instance.image)):
            self.add_error("image", "Rasmli savol uchun rasm yuklang.")
        return d
