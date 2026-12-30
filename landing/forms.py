from django import forms

from core.forms import StyledMixin
from .models import (
    LandingCourse,
    LandingFAQ,
    LandingGalleryImage,
    LandingInstructor,
    LandingLead,
    LandingNews,
    LandingPageSetting,
    LandingSlide,
    LandingTestimonial,
    NewsletterSubscriber,
)


SETTING_SECTIONS = [
    ("Brend va logotip", [
        ("brand_name", "Markaz nomi"), ("brand_city", "Shahar"), ("logo_image", "Logotip (bo'sh bo'lsa standart belgi)"),
    ]),
    ("Bosh ekran", [
        ("hero_title", "Sarlavha"), ("hero_accent", "Sarlavhaning rangli qismi"), ("hero_subtitle", "Sarlavha ostidagi matn"),
        ("hero_primary_label", "Asosiy tugma"), ("hero_secondary_label", "Ikkinchi tugma"),
        ("hero_feature_1", "Belgi 1"), ("hero_feature_2", "Belgi 2"), ("hero_feature_3", "Belgi 3"),
        ("hero_stat_value", "Ko'rsatkich"), ("hero_stat_text", "Ko'rsatkich matni"), ("hero_stat_subtext", "Ko'rsatkich izohi"),
        ("hero_card_image", "Rasm"),
    ]),
    ("Kurslar va afzalliklar", [
        ("course_section_title", "Kurslar: sarlavha"),
        ("advantage_1", "Afzallik 1"), ("advantage_2", "Afzallik 2"),
        ("advantage_3", "Afzallik 3"), ("advantage_4", "Afzallik 4"), ("advantage_5", "Afzallik 5"),
    ]),
    ("Ustozlar, fikrlar va savollar", [
        ("instructors_section_title", "Ustozlar: sarlavha"),
        ("testimonials_section_title", "Fikrlar: sarlavha"),
        ("testimonials_section_text", "Fikrlar: matn"), ("gallery_title", "Galereya sarlavhasi"),
        ("faq_title", "Savollar sarlavhasi"),
    ]),
    ("O'qish qanday boshlanadi", [
        ("steps_section_title", "Sarlavha"), ("steps_section_text", "Matn"),
        ("step1_title", "1-qadam"), ("step1_text", "1-qadam matni"), ("step2_title", "2-qadam"),
        ("step2_text", "2-qadam matni"), ("step3_title", "3-qadam"), ("step3_text", "3-qadam matni"),
    ]),
    ("Biz haqimizda", [
        ("about_title", "Sarlavha"), ("about_text", "Matn"), ("about_image", "Rasm"),
        ("about_stat1_value", "Raqam 1"), ("about_stat1_label", "Raqam 1 izohi"), ("about_stat2_value", "Raqam 2"),
        ("about_stat2_label", "Raqam 2 izohi"), ("about_stat3_value", "Raqam 3"), ("about_stat3_label", "Raqam 3 izohi"),
    ]),
    ("Ariza bo'limi", [
        ("enroll_title", "Ariza formasi sarlavhasi"), ("enroll_text", "Ariza formasi matni"),
    ]),
    ("Aloqa va ijtimoiy tarmoqlar", [
        ("phone", "Telefon"), ("address", "Manzil"), ("telegram_url", "Telegram havolasi"),
        ("instagram_url", "Instagram havolasi"), ("youtube_url", "YouTube havolasi"), ("linkedin_url", "LinkedIn havolasi"),
        ("newsletter_title", "Obuna sarlavhasi"), ("footer_copyright", "Pastki yozuv"),
        ("privacy_label", "Maxfiylik havolasi nomi"), ("privacy_url", "Maxfiylik havolasi"),
        ("terms_label", "Shartlar havolasi nomi"), ("terms_url", "Shartlar havolasi"),
    ]),
]


class LandingPageSettingForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = LandingPageSetting
        fields = [name for _title, items in SETTING_SECTIONS for name, _label in items]
        labels = {name: label for _title, items in SETTING_SECTIONS for name, label in items}
        widgets = {"about_text": forms.Textarea(attrs={"rows": 4}), "hero_subtitle": forms.Textarea(attrs={"rows": 2}),
                   "hero_card_image": forms.ClearableFileInput, "about_image": forms.ClearableFileInput,
                   "logo_image": forms.ClearableFileInput}

    def sections(self):
        return [(title, [self[name] for name, _label in items]) for title, items in SETTING_SECTIONS]


ITEM_LABELS = {
    "title": "Nomi", "subject": "Fan / Yo'nalish", "branch": "Filial (ixtiyoriy)", "card_description": "Kartadagi qisqa matn",
    "description": "To'liq tavsif", "image": "Rasm yuklash", "image_url": "Rasm havolasi (ixtiyoriy)", "icon": "Belgi",
    "duration": "Davomiyligi", "format": "O'qish shakli", "price": "Narxi", "modules": "Dastur (har bir modul yangi qatorda)",
    "order": "Tartib raqami", "is_active": "Saytda ko'rinsin", "name": "Ism va familiya", "role": "Lavozimi / kimligi",
    "photo": "Surat yuklash", "photo_url": "Surat havolasi (ixtiyoriy)", "telegram_url": "Telegram havolasi",
    "linkedin_url": "LinkedIn havolasi", "quote": "Fikr matni", "rating": "Baho (1-5)", "alt": "Rasm tavsifi",
    "caption": "Rasm izohi", "question": "Savol", "answer": "Javob",
}


class LandingCourseForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = LandingCourse
        labels = ITEM_LABELS
        fields = [
            "title", "subject", "branch", "card_description", "description", "image", "image_url", "icon",
            "duration", "format", "price", "modules", "order", "is_active",
        ]
        widgets = {"description": forms.Textarea(attrs={"rows": 4}), "modules": forms.Textarea(attrs={"rows": 6})}


class LandingNewsForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = LandingNews
        labels = {"image": "Rasm yuklash", "image_url": "Rasm havolasi (ixtiyoriy)", "is_active": "Saytda ko'rinsin"}
        fields = ["title", "summary", "body", "image", "image_url", "is_active"]
        widgets = {"body": forms.Textarea(attrs={"rows": 5})}


class LandingInstructorForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = LandingInstructor
        labels = ITEM_LABELS
        fields = [
            "name", "role", "photo", "photo_url", "telegram_url", "linkedin_url", "order", "is_active",
        ]


class LandingTestimonialForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = LandingTestimonial
        labels = ITEM_LABELS
        fields = ["name", "role", "quote", "photo", "photo_url", "rating", "order", "is_active"]
        widgets = {"quote": forms.Textarea(attrs={"rows": 4})}


class LandingSlideForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = LandingSlide
        labels = ITEM_LABELS
        fields = ["image", "image_url", "alt", "order", "is_active"]


class LandingGalleryImageForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = LandingGalleryImage
        labels = ITEM_LABELS
        fields = ["image", "image_url", "caption", "order", "is_active"]


class LandingFAQForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = LandingFAQ
        labels = ITEM_LABELS
        fields = ["question", "answer", "order", "is_active"]
        widgets = {"answer": forms.Textarea(attrs={"rows": 4})}


class LeadStatusForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = LandingLead
        fields = ["status", "branch", "notes"]
        widgets = {"notes": forms.Textarea(attrs={"rows": 2})}


class LeadForm(StyledMixin, forms.Form):
    name = forms.CharField(label="Ismingiz va familiyangiz", max_length=120)
    phone = forms.CharField(label="Telefon raqamingiz", max_length=30)
    branch = forms.IntegerField(required=False, widget=forms.HiddenInput)
    course = forms.ChoiceField(label="Yo'nalishni tanlang", required=False)
    website = forms.CharField(required=False)  # spam-botlar uchun tuzoq maydon

    def __init__(self, *args, courses=None, **kwargs):
        super().__init__(*args, **kwargs)
        choices = [(c.title, c.title) for c in (courses or [])]
        self.fields["course"].choices = [("", "—")] + choices

    def clean_phone(self):
        from crm.services import normalize_phone
        phone = normalize_phone(self.cleaned_data.get("phone"))
        if not phone:
            raise forms.ValidationError("Telefon raqamini +998 90 123 45 67 ko'rinishida kiriting.")
        return phone


class NewsletterForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = NewsletterSubscriber
        fields = ["email"]
