from django import forms

from core.forms import StyledMixin
from .models import (
    LandingCourse,
    LandingFAQ,
    LandingGalleryImage,
    LandingInstructor,
    LandingLead,
    LandingPageSetting,
    LandingSlide,
    LandingTestimonial,
    NewsletterSubscriber,
)


class LandingPageSettingForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = LandingPageSetting
        fields = "__all__"


class LandingCourseForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = LandingCourse
        fields = [
            "title", "card_description", "description", "image", "image_url", "icon", "duration", "format",
            "price", "modules", "order", "is_active",
        ]
        widgets = {"description": forms.Textarea(attrs={"rows": 4}), "modules": forms.Textarea(attrs={"rows": 6})}


class LandingInstructorForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = LandingInstructor
        fields = [
            "name", "role", "photo", "photo_url", "telegram_url", "linkedin_url", "order", "is_active",
        ]


class LandingTestimonialForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = LandingTestimonial
        fields = ["name", "role", "quote", "photo", "photo_url", "rating", "order", "is_active"]
        widgets = {"quote": forms.Textarea(attrs={"rows": 4})}


class LandingSlideForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = LandingSlide
        fields = ["image", "image_url", "alt", "order", "is_active"]


class LandingGalleryImageForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = LandingGalleryImage
        fields = ["image", "image_url", "caption", "order", "is_active"]


class LandingFAQForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = LandingFAQ
        fields = ["question", "answer", "order", "is_active"]
        widgets = {"answer": forms.Textarea(attrs={"rows": 4})}


class LeadStatusForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = LandingLead
        fields = ["status"]


class LeadForm(StyledMixin, forms.Form):
    name = forms.CharField(label="Ismingiz va familiyangiz", max_length=120)
    phone = forms.CharField(label="Telefon raqamingiz", max_length=30)
    course = forms.ChoiceField(label="Yo'nalishni tanlang")

    def __init__(self, *args, courses=None, **kwargs):
        super().__init__(*args, **kwargs)
        choices = [(c.title, c.title) for c in (courses or [])]
        self.fields["course"].choices = choices or [("", "Kurs tanlanmagan")]

    def clean_phone(self):
        import re
        raw = (self.cleaned_data.get("phone") or "").strip()
        digits = re.sub(r"\D", "", raw)
        if len(digits) == 9:
            digits = "998" + digits
        if len(digits) != 12 or not digits.startswith("998"):
            raise forms.ValidationError("Telefon raqamini +998 90 123 45 67 ko'rinishida kiriting.")
        return f"+{digits[:3]} {digits[3:5]} {digits[5:8]} {digits[8:10]} {digits[10:12]}"


class NewsletterForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = NewsletterSubscriber
        fields = ["email"]
