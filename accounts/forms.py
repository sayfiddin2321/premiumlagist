from django import forms
from django.contrib.auth import password_validation
from django.contrib.auth.forms import AuthenticationForm

from core.forms import StyledMixin
from core.i18n import translate
from courses.models import Course, Group
from .models import PlatformSetting, User


class LoginForm(AuthenticationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.error_messages = {
            "invalid_login": translate("auth.invalid_login"),
            "inactive": translate("auth.inactive"),
        }
        self.fields["username"].widget = forms.TextInput(attrs={"class": "input", "autofocus": True,
                                                                 "autocomplete": "username", "placeholder": translate("auth.username")})
        self.fields["password"].widget = forms.PasswordInput(attrs={"class": "input", "autocomplete": "current-password",
                                                                     "placeholder": translate("auth.password")})
        self.fields["username"].label = translate("auth.username")
        self.fields["password"].label = translate("auth.password")


class _AccountBase(StyledMixin, forms.ModelForm):
    password = forms.CharField(label="Parol", required=False, widget=forms.PasswordInput(render_value=False),
                               help_text="Kamida 8 belgi. Tahrirlashda bo'sh qoldirsangiz, parol o'zgarmaydi.")
    role = None

    class Meta:
        model = User
        fields = ["first_name", "last_name", "username", "phone", "is_active"]
        labels = {"first_name": "Ism", "last_name": "Familiya", "username": "Login", "phone": "Telefon (ixtiyoriy)",
                  "is_active": "Akkaunt faol"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["first_name"].required = True
        self.fields["last_name"].required = True
        self.fields["username"].help_text = "Harflar, raqamlar va @/./+/-/_ belgilari."
        if not self.instance.pk:
            self.fields["password"].required = True
            self.fields["is_active"].initial = True

    def clean_password(self):
        pw = self.cleaned_data.get("password")
        if pw:
            password_validation.validate_password(pw, self.instance if self.instance.pk else None)
        return pw

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = self.role
        if self.cleaned_data.get("password"):
            user.set_password(self.cleaned_data["password"])
        if commit:
            user.save()
        return user


class StudentForm(_AccountBase):
    role = User.ROLE_STUDENT
    group = forms.ModelChoiceField(label="Guruh", queryset=Group.objects.none(), required=False,
                                   empty_label="— guruhsiz —")
    courses = forms.ModelMultipleChoiceField(label="Individual kurslar", queryset=Course.objects.none(),
                                             required=False, widget=forms.CheckboxSelectMultiple)

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        from .scope import groups_visible
        self.fields["group"].queryset = groups_visible(user) if user else Group.objects.filter(is_archived=False)
        self.fields["courses"].queryset = Course.objects.filter(is_archived=False)
        if self.instance.pk:
            m = self.instance.group_memberships.first()
            self.fields["group"].initial = m.group_id if m else None
            self.fields["courses"].initial = list(self.instance.course_links.values_list("course_id", flat=True))
        self.order_fields(["first_name", "last_name", "username", "password", "phone", "group", "courses",
                           "is_active"])


class TeacherForm(_AccountBase):
    role = User.ROLE_TEACHER


class StaffProfileForm(StyledMixin, forms.ModelForm):
    bio = forms.CharField(
        label="Qisqacha ma'lumot (Bio)",
        max_length=255,
        required=False,
        widget=forms.Textarea(attrs={"rows": 3, "placeholder": "Tajriba, mutaxassislik yoki qisqacha izoh..."}),
    )

    class Meta:
        model = User
        fields = ["first_name", "last_name", "phone"]
        labels = {"first_name": "Ism", "last_name": "Familiya", "phone": "Telefon"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["first_name"].required = True
        self.fields["last_name"].required = True
        if self.instance.pk and self.instance.is_teacher_role:
            tp = getattr(self.instance, "teacher_profile", None)
            if tp:
                self.fields["bio"].initial = tp.bio
        else:
            self.fields.pop("bio", None)

    def save(self, commit=True):
        user = super().save(commit=commit)
        if commit and user.is_teacher_role and "bio" in self.cleaned_data:
            from .models import TeacherProfile
            TeacherProfile.objects.update_or_create(user=user, defaults={"bio": self.cleaned_data["bio"]})
        return user


class BulkStudentForm(StyledMixin, forms.Form):
    count = forms.IntegerField(label="Studentlar soni", min_value=1, max_value=300, initial=10)
    prefix = forms.RegexField(label="Login boshlanishi", regex=r"^[a-z][a-z0-9_]{1,19}$", initial="student",
                              error_messages={"invalid": "Faqat kichik lotin harflari, raqam va _ (2–20 belgi)."},
                              help_text="Masalan: student → student001, student002 …")
    group = forms.ModelChoiceField(label="Guruh", queryset=Group.objects.none(), required=False,
                                   empty_label="— guruhsiz —")
    courses = forms.ModelMultipleChoiceField(label="Individual kurslar", queryset=Course.objects.none(),
                                             required=False, widget=forms.CheckboxSelectMultiple)

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        from .scope import groups_visible
        self.fields["group"].queryset = groups_visible(user) if user else Group.objects.filter(is_archived=False)
        self.fields["courses"].queryset = Course.objects.filter(is_archived=False)


class SettingsForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = PlatformSetting
        fields = [
            "platform_name",
            "default_pass_percent",
            "default_max_attempts",
            "teachers_own_groups_only",
            "telegram_bot_token",
            "telegram_chat_id",
        ]
        widgets = {
            "telegram_bot_token": forms.TextInput(attrs={"placeholder": "123456789:AAH...", "autocomplete": "off"}),
            "telegram_chat_id": forms.TextInput(attrs={"placeholder": "123456789 yoki -1001234567890"}),
        }

    def clean_default_pass_percent(self):
        v = self.cleaned_data["default_pass_percent"]
        if not 1 <= v <= 100:
            raise forms.ValidationError("1 dan 100 gacha bo'lishi kerak.")
        return v

    def clean_default_max_attempts(self):
        v = self.cleaned_data["default_max_attempts"]
        if v < 1:
            raise forms.ValidationError("Kamida 1 ta urinish bo'lishi kerak.")
        return v
