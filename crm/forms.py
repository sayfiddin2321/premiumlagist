from django import forms
from django.utils import timezone

from accounts.models import User
from accounts.scope import groups_visible, limit_branch_field, students_visible
from core.forms import StyledMixin
from core.i18n import tr
from courses.models import Course, Group
from .models import Expense, LeadForm, Payment, Subject, Branch
from .services import normalize_phone


class BranchForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = Branch
        fields = [
            "name", "city", "address", "phone", "working_hours",
            "map_url", "latitude", "longitude",
            "telegram_chat_id", "is_headquarters", "is_active",
        ]
        widgets = {
            "telegram_chat_id": forms.TextInput(attrs={"placeholder": "-1001234567890 yoki 123456789"}),
            "map_url": forms.URLInput(attrs={"placeholder": "https://maps.google.com/?q=40.7821,72.3442"}),
            "latitude": forms.NumberInput(attrs={"step": "any", "placeholder": "40.7821"}),
            "longitude": forms.NumberInput(attrs={"step": "any", "placeholder": "72.3442"}),
        }

    def clean(self):
        import re
        d = super().clean()
        url = (d.get("map_url") or "").strip()
        if url and (d.get("latitude") is None or d.get("longitude") is None):
            # Match @lat,lon or q=lat,lon (Google Maps)
            m = re.search(r"[@?&](?:q=|ll=)?(-?\d+\.\d+),(-?\d+\.\d+)", url)
            if m:
                a, b = float(m.group(1)), float(m.group(2))
                # Yandex ll=lon,lat has lon > lat for Uzbekistan (~69-73 vs ~39-43)
                if "yandex" in url.lower() and "ll=" in url.lower() and a > 55 and b < 55:
                    d["latitude"], d["longitude"] = b, a
                else:
                    d["latitude"], d["longitude"] = a, b
        return d


class SubjectForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = Subject
        fields = ["name", "icon", "color", "image", "image_url", "description", "order", "is_active"]
        widgets = {
            "color": forms.TextInput(attrs={"type": "color", "style": "height:42px;padding:4px;"}),
            "image": forms.FileInput,
        }


class PaymentForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = Payment
        fields = ["branch", "student", "group", "course", "amount", "expected_amount", "discount",
                  "method", "status", "for_month", "note"]
        widgets = {
            "for_month": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        limit_branch_field(self, user)
        students = students_visible(user) if user else User.objects.filter(role=User.ROLE_STUDENT)
        groups = groups_visible(user) if user else Group.objects.filter(is_archived=False)
        # Nofaol o'quvchi ham qarzini to'lashi mumkin, shuning uchun ro'yxat oxirida turadi
        self.fields["student"].queryset = students.order_by("-is_active", "first_name", "username")
        self.fields["student"].label_from_instance = lambda u: f"{u.display_name} ({u.username})" + (
            "" if u.is_active else f" · {tr('Nofaol')}")
        self.fields["student"].widget.attrs["data-search"] = "1"
        self.fields["group"].queryset = groups
        self.fields["course"].queryset = Course.objects.filter(is_archived=False)
        self.fields["for_month"].input_formats = ["%Y-%m-%d"]
        self.fields["branch"].help_text = tr("Bo'sh qoldirsangiz, guruh yoki o'quvchi filiali olinadi.")
        for name in ("expected_amount", "discount"):
            self.fields[name].required = False
        for name in ("amount", "expected_amount", "discount"):
            self.fields[name].widget.attrs.update({"min": 0, "step": 1000, "inputmode": "numeric"})
        if not self.instance.pk:
            self.fields["for_month"].initial = timezone.localdate().replace(day=1)

    def clean(self):
        d = super().clean()
        for name in ("amount", "expected_amount", "discount"):
            d[name] = d.get(name) or 0
            if d[name] < 0:
                self.add_error(name, "Summa manfiy bo'lishi mumkin emas.")
        # Holat summalardan hisoblanadi, shunda hisobot bilan zid bo'lib qolmaydi.
        need = max(0, (d["expected_amount"] or d["amount"]) - d["discount"])
        if d["amount"] >= need and d["amount"] > 0:
            d["status"] = "paid"
        elif d["amount"] > 0:
            d["status"] = "partial"
        elif d.get("status") == "paid" and d["discount"] == 0:
            self.add_error("amount", "To'lov summasini kiriting.")
        return d


class ExpenseForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = Expense
        fields = ["branch", "category", "title", "amount", "expense_date", "note"]
        widgets = {
            "expense_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        limit_branch_field(self, user)
        self.fields["expense_date"].input_formats = ["%Y-%m-%d"]
        self.fields["amount"].widget.attrs.update({"min": 1, "step": 1000, "inputmode": "numeric"})
        if not self.instance.pk:
            self.fields["expense_date"].initial = timezone.localdate()

    def clean_amount(self):
        v = self.cleaned_data["amount"]
        if v <= 0:
            raise forms.ValidationError("Summa noldan katta bo'lishi kerak.")
        return v


class ManualLeadForm(StyledMixin, forms.ModelForm):
    SOURCE_CHOICES = [
        ("instagram_dm", "Instagram Direct / Bio"),
        ("phone_call", "Telefon qo'ng'iroq"),
        ("walk_in", "Ofisga kelgan (Oflayn)"),
        ("telegram", "Telegram kanal / DM"),
        ("referral", "Tanish-bilish (Tavsiya)"),
        ("instagram_target", "Instagram Target"),
        ("landing", "Web-sayt"),
    ]
    source = forms.ChoiceField(label="Manba", choices=SOURCE_CHOICES, initial="phone_call")

    class Meta:
        from landing.models import LandingLead
        model = LandingLead
        fields = ["name", "phone", "branch", "subject", "course", "source", "status", "notes"]
        labels = {"name": "Ism", "phone": "Telefon", "course": "Kurs", "status": "Bosqich"}
        widgets = {"notes": forms.Textarea(attrs={"rows": 3, "placeholder": "Mijoz qiziqishi, qulay vaqti va izoh..."})}

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        limit_branch_field(self, user)
        self.fields["subject"].queryset = Subject.objects.filter(is_active=True)
        self.fields["course"].required = False
        self.fields["phone"].widget.attrs.update({"placeholder": "+998 90 123 45 67", "inputmode": "tel"})

    def clean_phone(self):
        phone = normalize_phone(self.cleaned_data.get("phone"), strict=False)
        if not phone:
            raise forms.ValidationError("Telefon raqamini to'liq kiriting.")
        return phone

    def clean(self):
        d = super().clean()
        if not d.get("course"):
            d["course"] = d["subject"].name if d.get("subject") else "Umumiy ariza"
        return d


class LeadUpdateForm(StyledMixin, forms.ModelForm):
    """Lid kartochkasidagi boshqaruv paneli."""

    class Meta:
        from landing.models import LandingLead
        model = LandingLead
        fields = ["status", "branch", "assigned_to", "next_contact_at", "lost_reason"]
        labels = {"status": "Bosqich"}
        widgets = {"next_contact_at": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M")}

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        limit_branch_field(self, user)
        staff = User.objects.filter(is_active=True, role__in=[User.ROLE_ADMIN, User.ROLE_BRANCH_ADMIN])
        if user and user.is_branch_admin_role:
            staff = staff.filter(branch_id=user.branch_id)
        self.fields["assigned_to"].queryset = staff.order_by("first_name", "username")
        self.fields["assigned_to"].label_from_instance = lambda u: u.display_name
        self.fields["next_contact_at"].input_formats = ["%Y-%m-%dT%H:%M"]


class LeadFormForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = LeadForm
        fields = ["title", "slug", "headline", "text", "benefits", "price_text", "image", "branch", "subject", "course",
                  "question", "question_options", "button_label", "success_text", "bot_text", "is_active"]
        widgets = {
            "text": forms.Textarea(attrs={"rows": 3}), "benefits": forms.Textarea(attrs={"rows": 4}),
            "question_options": forms.Textarea(attrs={"rows": 3}), "success_text": forms.Textarea(attrs={"rows": 2}),
            "bot_text": forms.Textarea(attrs={"rows": 4}), "image": forms.FileInput(attrs={"accept": "image/*"}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        limit_branch_field(self, user)
        self.fields["subject"].queryset = Subject.objects.filter(is_active=True)
        self.fields["course"].label_from_instance = lambda c: c.title

